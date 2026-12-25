"""Patient e-mail updates. Every step of a claim, from creation to settlement, is mailed to the patient over SMTP.

Flow: `audit.transition` / `audit.record` note which claim moved to which state in the session; once that session
commits, `_after_commit` hands each note to `deliver`, which builds the message from the committed claim, sends it and
stores an `EmailLog` row. Mail never blocks or breaks the claim itself: failures are logged, not raised.
The AI recommends, a human decides: these mails only report what the rules engine and the reviewer already decided."""
import html as H
import json
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from typing import Optional

from sqlalchemy import event
from sqlmodel import Session, select

from . import audit, auth, claims, models
from .config import settings
from .engine.refdata import load
from .models import ClaimRow, EmailLog
from .schemas import ClaimState as S
from .tracker import aware

# the stages a patient sees. AI review and "incomplete" are automatic, instant steps, so they get no mail of their own.
NOTIFY = {S.SUBMITTED, S.DOCS_CHECK, S.AWAITING_HOSPITAL, S.REVIEWER_QUEUE, S.APPROVED, S.REJECTED, S.SETTLEMENT}
KEY = "assura_notify"
IST = timezone(timedelta(hours=5, minutes=30))
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="assura-mail")

STEP = {   # how each state is named in the history list
    "SUBMITTED": "Claim received", "DOCS_CHECK": "Documents being checked", "INCOMPLETE": "Documents incomplete",
    "AWAITING_HOSPITAL": "Waiting for the hospital", "AI_REVIEW": "Automatic review", "REVIEWER_QUEUE": "With an insurance reviewer",
    "QUERY_RAISED": "Reviewer asked the hospital a question", "APPROVED": "Approved", "REJECTED": "Rejected",
    "SETTLEMENT": "Payment released"}
SHOWN_IN_HISTORY = {"SUBMITTED", "DOCS_CHECK", "AWAITING_HOSPITAL", "REVIEWER_QUEUE", "QUERY_RAISED", "APPROVED", "REJECTED", "SETTLEMENT"}


# ------------------------------------------------------------------ who gets the mail
def patient_email(policy_no: str) -> str:
    """The signed-up patient who holds this policy. Empty when no account (so no address) is on file."""
    for u in auth.users("patient").values():
        if policy_no and policy_no in u.get("policies", []) and "@" in u.get("login_id", ""):
            return u["login_id"]
    return _bought_by_email(policy_no)


def _bought_by_email(policy_no: str) -> str:
    """The e-mail of the patient who bought this policy in the portal, if any: a signed-up account or a seeded demo one."""
    if not policy_no:
        return ""
    with Session(models.engine) as s:
        bought = s.exec(select(models.PurchasedPolicy).where(models.PurchasedPolicy.policy_no == policy_no)).first()
        if not bought:
            return ""
        acct = s.exec(select(models.PatientAccount).where(models.PatientAccount.patient_id == bought.patient_id)).first()
    if acct:
        return acct.email
    return next((u["login_id"] for u in auth.users("patient").values()
                 if u.get("patient_id") == bought.patient_id and "@" in u.get("login_id", "")), "")


def _money(n) -> str:
    d = str(int(round(float(n or 0))))
    return "Rs. " + (d if len(d) <= 3 else ",".join(filter(None, [d[:-3][::-1][i:i + 2][::-1] for i in range(0, len(d[:-3]), 2)][::-1])) + "," + d[-3:])


def _when(dt: Optional[datetime]) -> str:
    return aware(dt).astimezone(IST).strftime("%d %b %Y, %I:%M %p IST") if dt else ""


# ------------------------------------------------------------------ the message
def _headline(row: ClaimRow, state: S, card: dict) -> tuple[str, str]:
    """(subject suffix, plain-language paragraph) for the new state."""
    pre = row.claim_type == "preauth"
    name = "pre-authorization request" if pre else "claim"
    hosp = row.hospital or "the hospital"
    if state == S.SUBMITTED:
        return "received", f"{hosp} has submitted a {name} on your policy. We have it and will keep you posted at every step."
    if state == S.DOCS_CHECK:
        return "documents being checked", "We are reading and checking the documents the hospital sent. This usually takes a few minutes."
    if state == S.AWAITING_HOSPITAL:
        return "waiting for the hospital", ("We need something from the hospital before we can go further. You do not need to do anything; "
                                            "we have told them what is missing.")
    if state == S.REVIEWER_QUEUE:
        return "with an insurance reviewer", ("The automatic checks are done and your " + name + " is now with an insurance reviewer, "
                                              "who makes the final decision. A decision is expected within 24 hours.")
    if state == S.APPROVED:
        if pre:
            return "approved", f"Good news: your pre-authorization is approved with a cashless limit of {_money(card.get('payable'))}. The hospital will raise the discharge claim after treatment."
        return "approved", "Good news: your claim is approved. The insurer is now preparing the payment."
    if state == S.REJECTED:
        return "rejected", ("Your " + name + " could not be approved. The reasons are below, with the policy wording they come from. "
                            "You are entitled to appeal; contact the insurer or your hospital's insurance desk.")
    return "payment released", "The insurer has released the payment for your claim. This claim is now settled."


def _history(s: Session, claim_id: int) -> list[tuple[str, str]]:
    return [(_when(a.ts), "Claim received" if a.action == "claim_submitted" else STEP.get(a.after, a.after.title()))
            for a in audit.trail(s, claim_id)
            if a.action == "claim_submitted" or (a.action == "state_change" and a.after in SHOWN_IN_HISTORY)]


def build(s: Session, row: ClaimRow, state: S) -> tuple[str, str, str]:
    """(subject, plain text, html) for one update."""
    card = claims.patient_card(row)
    pre = row.claim_type == "preauth"
    kind = "Pre-authorization" if pre else "Claim"
    suffix, para = _headline(row, state, card)
    subject = re.sub(r"\s+", " ", f"Assura · {kind} #{row.id} {suffix}")
    pol = load().policies.get(claims.owner_policy(row), {})
    holder = row.patient or pol.get("holder_name") or "Policyholder"
    stages = card["tracker"]["stages"]
    bd = claims._decided_breakdown(row)
    rej = claims.rejection_summary(row)

    rows = [("Reference", f"{kind} #{row.id}"), ("Patient", holder), ("Hospital", row.hospital),
            ("Policy", f"{row.policy_no or row.declared_policy_no}" + (f" · {pol['plan']}" if pol else "")),
            ("Insurer", card.get("provider_name")), ("Admission", card.get("admission_date")), ("Discharge", card.get("discharge_date")),
            ("Treatment", card.get("procedure") or card.get("diagnosis")),
            ("Amount billed" if not pre else "Estimated cost", _money(card.get("billed") or card.get("estimated_cost")) if (card.get("billed") or card.get("estimated_cost")) else ""),
            ("Status now", STEP.get(state.value, state.value)), ("With", {"Hospital": "the hospital", "TPA-AI": "Assura (automatic checks)", "Reviewer": "an insurance reviewer",
                                                                        "Insurer": "the insurer", "Patient": "you"}.get(row.owner, row.owner)),
            ("What happens next", row.pending_action),
            ("Expected by", _when(row.sla_due_at) if row.sla_due_at and state not in (S.REJECTED, S.SETTLEMENT) else ""),
            ("Last updated", _when(row.updated_at))]
    rows = [(k, v) for k, v in rows if v]

    money: list[tuple[str, str]] = []
    disallowed: list[dict] = []
    if bd and state in (S.APPROVED, S.SETTLEMENT):
        money = ([("Cashless limit approved", _money(bd["payable"]))] if pre else
                 [("Claimed", _money(bd["claimed"])), ("Insurer pays", _money(bd["payable"])), ("You pay", _money(bd["patient_owes"]))])
        disallowed = bd.get("disallowed") or []
    reasons = (rej or {}).get("reasons") or []
    note = (rej or {}).get("reviewer_note") or ""
    hist = _history(s, row.id)
    link = f"{settings.public_app_url.rstrip('/')}/patient/claims/{row.id}"

    # ---- plain text
    t = [f"Hello {holder},", "", para, ""]
    t += [f"{k}: {v}" for k, v in rows] + [""]
    t += ["Progress: " + "  >  ".join(f"[{'x' if st['status'] == 'done' else '>' if st['status'] == 'current' else 'X' if st['status'] == 'rejected' else ' '}] {st['label']}" for st in stages), ""]
    if money:
        t += ["Payment"] + [f"  {k}: {v}" for k, v in money] + [""]
    if disallowed:
        t += ["Not covered in this claim"] + [f"  {d['item']} ({_money(d['amount'])}): {d['reason']} [clause {d['clause_id']}]" for d in disallowed] + [""]
    if reasons:
        t += ["Why it was rejected"] + [f"  {r['title']}: {r['detail']}" + (f" [clause {r['clause_id']}]" if r['clause_id'] else "") + (f"\n    \"{r['clause_text']}\"" if r.get('clause_text') else "") for r in reasons] + [""]
    if note:
        t += ["Note from the reviewer", f"  {note}", ""]
    if hist:
        t += ["Timeline"] + [f"  {w} - {lbl}" for w, lbl in hist] + [""]
    t += [f"Follow this {kind.lower()} any time: {link}", "",
          "This is an automatic update from Assura. The AI recommends; a person at the insurer makes every final decision. Please do not reply to this email."]
    text = "\n".join(t)

    # ---- html
    e = H.escape
    def table(items, bold_last=False):
        return "<table style='border-collapse:collapse;width:100%'>" + "".join(
            f"<tr><td style='padding:6px 12px 6px 0;color:#64748b;vertical-align:top;width:38%'>{e(str(k))}</td><td style='padding:6px 0;color:#0f172a;font-weight:600'>{e(str(v))}</td></tr>" for k, v in items) + "</table>"
    def section(title, inner):
        return f"<h3 style='margin:22px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#475569'>{e(title)}</h3>{inner}"
    pills = "".join(
        f"<span style='display:inline-block;margin:2px 4px 2px 0;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:600;"
        + ("background:#16a34a;color:#fff" if st["status"] == "done" else "background:#0369a1;color:#fff" if st["status"] == "current"
           else "background:#dc2626;color:#fff" if st["status"] == "rejected" else "background:#e2e8f0;color:#64748b")
        + f"'>{'&#10003; ' if st['status'] == 'done' else ''}{e(st['label'])}</span>" for st in stages)
    body = [f"<p style='font-size:15px;margin:0 0 6px'>Hello {e(holder)},</p><p style='font-size:15px;line-height:1.55;margin:0 0 4px'>{e(para)}</p>",
            section("Progress", pills), section("Details", table(rows))]
    if money:
        body.append(section("Payment", table(money)))
    if disallowed:
        body.append(section("Not covered in this claim", "<ul style='margin:0;padding-left:18px'>" + "".join(
            f"<li style='margin:4px 0'>{e(d['item'])} ({e(_money(d['amount']))}): {e(d['reason'])} <span style='color:#64748b'>[clause {e(str(d['clause_id']))}]</span></li>" for d in disallowed) + "</ul>"))
    if reasons:
        body.append(section("Why it was rejected", "".join(
            f"<div style='margin:0 0 10px;padding:10px 12px;border-left:4px solid #dc2626;background:#fef2f2'><strong>{e(r['title'])}</strong><br>{e(r['detail'])}"
            + (f" <span style='color:#64748b'>[clause {e(str(r['clause_id']))}]</span>" if r["clause_id"] else "")
            + (f"<br><em style='color:#475569'>&ldquo;{e(r['clause_text'])}&rdquo;</em>" if r.get("clause_text") else "") + "</div>" for r in reasons)))
    if note:
        body.append(section("Note from the reviewer", f"<p style='margin:0'>{e(note)}</p>"))
    if hist:
        body.append(section("Timeline", table(hist)))
    body.append(f"<p style='margin:26px 0 0'><a href='{e(link)}' style='background:#0369a1;color:#fff;text-decoration:none;padding:11px 20px;border-radius:8px;font-weight:600;display:inline-block'>"
                f"Track this {e(kind.lower())}</a></p>")
    page = ("<div style='background:#f1f5f9;padding:24px 12px;font-family:Segoe UI,Arial,sans-serif'>"
            "<div style='max-width:600px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #e2e8f0'>"
            f"<div style='background:linear-gradient(135deg,#0ea5e9,#0369a1);color:#fff;padding:18px 24px'><div style='font-size:20px;font-weight:700'>Assura</div>"
            f"<div style='font-size:13px;opacity:.9'>{e(kind)} #{row.id} · {e(suffix)}</div></div>"
            f"<div style='padding:22px 24px;color:#0f172a'>{''.join(body)}</div>"
            "<div style='padding:14px 24px;background:#f8fafc;color:#64748b;font-size:12px;line-height:1.5'>This is an automatic update from Assura. "
            "The AI recommends; a person at the insurer makes every final decision. Please do not reply to this email.</div></div></div>")
    return subject, text, page


# ------------------------------------------------------------------ sending
def smtp_ready() -> bool:
    """True when some way of sending mail is configured: the HTTPS API (BREVO_API_KEY) or an SMTP server."""
    return bool(settings.brevo_api_key.strip() or settings.smtp_host.strip())


def send_api(to: str, subject: str, text: str, html: str) -> None:
    """One message through Brevo's HTTPS API. Render's free tier blocks the SMTP ports but allows HTTPS."""
    sender = settings.smtp_from or settings.smtp_user
    if not sender:
        raise RuntimeError("Set SMTP_FROM (a sender address verified in Brevo)")
    body = json.dumps({"sender": {"name": settings.smtp_from_name, "email": sender}, "to": [{"email": to}],
                       "subject": subject, "htmlContent": html, "textContent": text}).encode()
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=body, method="POST",
                                 headers={"api-key": settings.brevo_api_key.strip(), "content-type": "application/json",
                                          "accept": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=settings.smtp_timeout).read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Brevo HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}") from None


def send_mail(to: str, subject: str, text: str, html: str) -> None:
    """HTTPS API when BREVO_API_KEY is set, otherwise SMTP."""
    (send_api if settings.brevo_api_key.strip() else send_smtp)(to, subject, text, html)


def send_smtp(to: str, subject: str, text: str, html: str) -> None:
    """One message over SMTP (STARTTLS, SSL or plain, from the SMTP_* settings). Raises on any failure."""
    sender = settings.smtp_from or settings.smtp_user
    if not sender:
        raise RuntimeError("Set SMTP_FROM or SMTP_USER so the mail has a sender address")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = formataddr((settings.smtp_from_name, sender)), to, subject
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    sec, ctx = settings.smtp_security.lower(), ssl.create_default_context()
    cls = smtplib.SMTP_SSL if sec == "ssl" else smtplib.SMTP
    kw = {"context": ctx} if sec == "ssl" else {}
    with cls(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout, **kw) as srv:
        if sec == "starttls":
            srv.starttls(context=ctx)
        if settings.smtp_user:
            srv.login(settings.smtp_user, settings.smtp_password)
        srv.send_message(msg)


def deliver(claim_id: int, state_value: str) -> Optional[int]:
    """Build, send and log one update. Returns the EmailLog id. Never raises."""
    try:
        with Session(models.engine) as s:
            row = s.get(ClaimRow, claim_id)
            if not row:
                return None
            subject, text, page = build(s, row, S(state_value))
            to = patient_email(claims.owner_policy(row))
            log = EmailLog(claim_id=claim_id, state=state_value, to_addr=to, subject=subject, body_text=text, body_html=page)
            target = settings.smtp_redirect_to.strip() or to
            if not to:
                log.status, log.error = "skipped", "No patient e-mail address is on file for this policy"
            elif not smtp_ready():
                log.status, log.error = "skipped", "E-mail is not configured (set BREVO_API_KEY or SMTP_HOST)"
            else:
                try:
                    send_mail(target, subject, text, page)
                    log.status = "sent"
                    if target != to:
                        log.error = f"Redirected to {target} (SMTP_REDIRECT_TO)"
                except Exception as exc:                       # mail trouble must never touch the claim
                    log.status, log.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
            s.add(log)
            s.commit()
            return log.id
    except Exception:
        return None


# ------------------------------------------------------------------ policy purchase confirmation
def build_policy(policy_no: str, name: str) -> Optional[tuple[str, str, str]]:
    """(subject, plain text, html) confirming a bought policy, or None if it does not exist."""
    p = load().policies.get(policy_no)
    if not p:
        return None
    prov = load().providers.get(p["provider"], {}).get("name", "")
    terms = claims.policy_terms(p)
    with Session(models.engine) as s:
        row = s.exec(select(models.PurchasedPolicy).where(models.PurchasedPolicy.policy_no == policy_no)).first()
    premium = row.premium if row else 0
    ped = ", ".join(p.get("declared_ped") or []) or "None declared"
    link = f"{settings.public_app_url.rstrip('/')}/patient/policies/{policy_no}"
    rows = [("Policy number", policy_no), ("Plan", p["plan"]), ("Insurer", prov), ("Policy holder", p["holder_name"]),
            ("Date of birth", p["dob"]), ("Sum insured", _money(p["sum_insured"])), ("Yearly premium", f"{_money(premium)} (demo: nothing was charged)"),
            ("Valid", f"{p['period_start']} to {p['period_end']}"), ("Declared pre-existing conditions", ped)]
    subject = f"Assura · Your policy {policy_no} is active"
    para = f"Thank you for choosing Assura. Your {p['plan']} policy is active from {p['period_start']}."
    keep = ("Room rent", "ICU", "Co-payment", "Cashless treatment")
    benefits = [(b["label"], b["value"]) for b in terms["benefits"] if b["label"] in keep]
    waits = [(w["label"], w["value"]) for w in terms["waiting_periods"]]
    t = [f"Hello {name},", "", para, ""] + [f"{k}: {v}" for k, v in rows] + ["", "Key benefits"] + [f"  {k}: {v}" for k, v in benefits] \
        + ["", "Waiting periods (counted from the start date)"] + [f"  {k}: {v}" for k, v in waits] \
        + ["", f"See the full policy, wording and cashless hospitals: {link}", "",
           "This is a demo with synthetic data. Please do not reply to this email."]
    e = H.escape
    def table(items):
        return "<table style='border-collapse:collapse;width:100%'>" + "".join(
            f"<tr><td style='padding:6px 12px 6px 0;color:#64748b;vertical-align:top;width:42%'>{e(str(k))}</td><td style='padding:6px 0;color:#0f172a;font-weight:600'>{e(str(v))}</td></tr>" for k, v in items) + "</table>"
    def section(title, inner):
        return f"<h3 style='margin:22px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#475569'>{e(title)}</h3>{inner}"
    body = (f"<p style='font-size:15px;margin:0 0 6px'>Hello {e(name)},</p><p style='font-size:15px;line-height:1.55;margin:0'>{e(para)}</p>"
            + section("Your policy", table(rows)) + section("Key benefits", table(benefits)) + section("Waiting periods", table(waits))
            + f"<p style='margin:26px 0 0'><a href='{e(link)}' style='background:#0369a1;color:#fff;text-decoration:none;padding:11px 20px;border-radius:8px;font-weight:600;display:inline-block'>View my policy</a></p>")
    page = ("<div style='background:#f1f5f9;padding:24px 12px;font-family:Segoe UI,Arial,sans-serif'>"
            "<div style='max-width:600px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #e2e8f0'>"
            "<div style='background:linear-gradient(135deg,#0ea5e9,#0369a1);color:#fff;padding:18px 24px'><div style='font-size:20px;font-weight:700'>Assura</div>"
            f"<div style='font-size:13px;opacity:.9'>Policy confirmation · {e(policy_no)}</div></div>"
            f"<div style='padding:22px 24px;color:#0f172a'>{body}</div>"
            "<div style='padding:14px 24px;background:#f8fafc;color:#64748b;font-size:12px;line-height:1.5'>This is a demo with synthetic data. Please do not reply to this email.</div></div></div>")
    return subject, "\n".join(t), page


def deliver_policy(policy_no: str, to: str, name: str) -> Optional[int]:
    """Build, send and log the purchase confirmation (claim_id 0: it belongs to no claim). Never raises."""
    try:
        built = build_policy(policy_no, name)
        if not built:
            return None
        subject, text, page = built
        log = EmailLog(claim_id=0, state="POLICY_PURCHASED", to_addr=to, subject=subject, body_text=text, body_html=page)
        target = settings.smtp_redirect_to.strip() or to
        if "@" not in to:
            log.status, log.error = "skipped", "No e-mail address is on file for this patient"
        elif not smtp_ready():
            log.status, log.error = "skipped", "E-mail is not configured (set BREVO_API_KEY or SMTP_HOST)"
        else:
            try:
                send_mail(target, subject, text, page)
                log.status = "sent"
                if target != to:
                    log.error = f"Redirected to {target} (SMTP_REDIRECT_TO)"
            except Exception as exc:
                log.status, log.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
        with Session(models.engine) as s:
            s.add(log)
            s.commit()
            return log.id
    except Exception:
        return None


def policy_purchased(policy_no: str, to: str, name: str) -> None:
    """Mail the buyer their policy confirmation (in the background unless SMTP_ASYNC is off)."""
    if settings.smtp_async:
        _pool.submit(deliver_policy, policy_no, to, name)
    else:
        deliver_policy(policy_no, to, name)


def _run(claim_id: int, state_value: str) -> None:
    if settings.smtp_async:
        _pool.submit(deliver, claim_id, state_value)
    else:
        deliver(claim_id, state_value)


# ------------------------------------------------------------------ hook: mail after the claim change is committed
def note(s: Session, claim_id: int, state: S) -> None:
    """Called by the audit module whenever a claim reaches a new state; mailed once the session commits."""
    if state in NOTIFY:
        s.info.setdefault(KEY, []).append((claim_id, state.value))


@event.listens_for(Session, "after_commit")
def _after_commit(s) -> None:
    for claim_id, state in s.info.pop(KEY, []):
        _run(claim_id, state)


@event.listens_for(Session, "after_rollback")
def _after_rollback(s) -> None:
    s.info.pop(KEY, None)


if __name__ == "__main__":     # python -m app.notify you@example.com  -> checks the SMTP settings with a test mail
    import sys
    dest = sys.argv[1] if len(sys.argv) > 1 else settings.smtp_redirect_to
    if not smtp_ready() or not dest:
        sys.exit("Set BREVO_API_KEY or SMTP_HOST (and the other values) in backend/.env and pass a destination address.")
    send_mail(dest, "Assura test message", "Mail is working. Patient claim updates will be sent from this address.",
              "<p>Mail is working. Patient claim updates will be sent from this address.</p>")
    print(f"Test message sent to {dest}")
