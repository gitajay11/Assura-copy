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
from typing import NamedTuple, Optional

from sqlalchemy import event
from sqlmodel import Session, select

from . import audit, auth, claims, models
from .config import settings
from .engine.refdata import load
from .fmt import rs
from .mailtext import CHOICES, local_date, nice_dates, note_text, translator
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
def _holder(policy_no: str) -> tuple[str, str]:
    """(e-mail, patient id) of the patient who holds this policy, seeded or bought in the portal; empty when there is no account."""
    if not policy_no:
        return "", ""
    seeded = [u for u in auth.users("patient").values() if "@" in u.get("login_id", "")]
    u = next((u for u in seeded if policy_no in u.get("policies", [])), None)
    if u:
        return u["login_id"], u["patient_id"]
    with Session(models.engine) as s:
        bought = s.exec(select(models.PurchasedPolicy).where(models.PurchasedPolicy.policy_no == policy_no)).first()
        if not bought:
            return "", ""
        pid = bought.patient_id
        acct = s.exec(select(models.PatientAccount).where(models.PatientAccount.patient_id == pid)).first()
        if acct:
            return acct.email, pid
    return next((u["login_id"] for u in seeded if u.get("patient_id") == pid), ""), pid


def patient_email(policy_no: str) -> str:
    """The patient who holds this policy. Empty when no account (so no address) is on file."""
    return _holder(policy_no)[0]


def mail_language(s: Session, patient_id: str) -> str:
    """What this patient chose for their mails (en, ta or both); English until they choose."""
    pref = s.get(models.PatientPreference, patient_id) if patient_id else None
    return pref.mail_lang if pref and pref.mail_lang in CHOICES else "en"


def _when(dt: Optional[datetime]) -> str:
    return aware(dt).astimezone(IST).strftime("%d %b %Y, %I:%M %p IST") if dt else ""


# ------------------------------------------------------------------ the message
def _headline(row: ClaimRow, state: S, card: dict, T) -> tuple[str, str]:
    """(subject suffix, plain-language paragraph) for the new state."""
    pre = row.claim_type == "preauth"
    name = "pre-authorization request" if pre else "claim"
    ap = (card.get("appeal") or {}).get("status")
    if state == S.SUBMITTED:
        return T("received"), T("{hosp} has submitted a " + name + " on your policy. We have it and will keep you posted at every step.",
                                hosp=row.hospital or T("the hospital"))
    if state == S.DOCS_CHECK:
        return T("documents being checked"), T("We are reading and checking the documents the hospital sent. This usually takes a few minutes.")
    if state == S.AWAITING_HOSPITAL:
        return T("waiting for the hospital"), T("We need something from the hospital before we can go further. You do not need to do anything; "
                                                "we have told them what is missing.")
    if state == S.REVIEWER_QUEUE and ap == "open":
        return T("appeal with a new reviewer"), T("Your appeal is now with a different insurance reviewer, not the one who made the first decision. "
                                                 "You do not need to do anything; we will write to you when it is decided.")
    if state == S.APPROVED and ap == "approved" and not pre:
        return T("appeal accepted"), T("Good news: your appeal was accepted and your claim is approved. The insurer is now preparing the payment.")
    if state == S.REJECTED and ap == "rejected":
        return T("appeal not accepted"), T("A different reviewer looked at your appeal and the decision has not changed. The reasons are below. "
                                          "If you still disagree, you can complain to the Insurance Ombudsman, free of charge.")
    if state == S.REVIEWER_QUEUE:
        return T("with an insurance reviewer"), T("The automatic checks are done and your " + name + " is now with an insurance reviewer, "
                                                  "who makes the final decision. The insurer should answer within " + ("1 hour." if pre else "3 hours."))
    if state == S.APPROVED:
        if pre:
            return T("approved"), T("Good news: your pre-authorization is approved with a cashless limit of {amt}. The hospital will raise the "
                                    "discharge claim after treatment.", amt=rs(card.get("payable")))
        return T("approved"), T("Good news: your claim is approved. The insurer is now preparing the payment.")
    if state == S.REJECTED:
        return T("rejected"), T("Your " + name + " could not be approved. The reasons are below, with the policy wording they come from. "
                                "If you think this is wrong, you can appeal within {days} days: open the claim in Assura and press Appeal this decision.",
                                days=load().rules["appeal"]["window_days"])
    return T("payment released"), T("The insurer has released the payment for your claim. This claim is now settled.")


# ---- the look every mail shares. Mail apps ignore most modern CSS, so it is tables and inline styles.
def _brand() -> str:
    """The logo and name at the top of every mail. Mail apps do not draw SVG, so the logo is a PNG served by the web app;
    a table keeps the two side by side everywhere, and the name still shows when images are switched off."""
    src = H.escape(f"{settings.public_app_url.rstrip('/')}/mail-logo.png", quote=True)
    return ("<table role='presentation' style='border-collapse:collapse;margin:0 0 6px'><tr>"
            f"<td style='padding:0 11px 0 0'><img src='{src}' width='40' height='40' alt='' style='display:block;border:0;width:40px;height:40px'></td>"
            "<td style='font-size:22px;font-weight:700;color:#fff'>Assura</td></tr></table>")


def _table(items) -> str:
    return "<table style='border-collapse:collapse;width:100%;table-layout:fixed'>" + "".join(
        f"<tr><td width='40%' style='padding:6px 12px 6px 0;color:#64748b;vertical-align:top;word-wrap:break-word'>{H.escape(str(k))}</td>"
        f"<td style='padding:6px 0;color:#0f172a;font-weight:600;vertical-align:top;word-wrap:break-word'>{H.escape(str(v))}</td></tr>" for k, v in items) + "</table>"


def _section(title: str, inner: str) -> str:
    return f"<h3 style='margin:24px 0 8px;font-size:13px;letter-spacing:.04em;text-transform:uppercase;color:#475569'>{H.escape(title)}</h3>{inner}"


def _button(link: str, label: str) -> str:
    """A full-width button, easy to hit on a phone."""
    return (f"<a href='{H.escape(link, quote=True)}' style='display:block;margin:20px 0 4px;padding:16px 20px;border-radius:10px;background:#0369a1;"
            f"color:#fff;text-align:center;text-decoration:none;font-size:17px;font-weight:700'>{H.escape(label)} &rarr;</a>")


def _step(stages: list[dict], T) -> str:
    """'Step 3 of 5: Reviewer'."""
    at = next((i for i, st in enumerate(stages) if st["status"] in ("current", "rejected")), None)
    if at is None:
        return T("All {total} steps are done", total=len(stages))
    return T("Step {n} of {total}: {label}", n=at + 1, total=len(stages), label=T(stages[at]["label"]))


# one short word per step: five names share a phone's width
SHORT = {"Submitted": "Sent", "Documents check": "Checks", "Reviewer": "Review", "Authorization decision": "Decision", "Settlement": "Paid"}


def _progress_bar(stages: list[dict], T) -> str:
    """One coloured bar per step with its name below; the words and the tick carry the meaning too, not only the colour."""
    fill = dict(done="#16a34a", current="#0ea5e9", rejected="#dc2626")
    ink = dict(done="#15803d", current="#0369a1", rejected="#b91c1c")
    mark = dict(done="&#10003;<br>", rejected="&#10007;<br>", current="&#9679;<br>")
    w = 100 // len(stages)
    bars = "".join(f"<td width='{w}%' style='padding:0 2px'><div style='height:10px;border-radius:5px;font-size:0;line-height:0;"
                   f"background:{fill.get(st['status'], '#e2e8f0')}'>&nbsp;</div></td>" for st in stages)
    names = "".join(f"<td width='{w}%' style='padding:6px 0 0;vertical-align:top;text-align:center;font-size:11px;line-height:1.35;"
                    f"font-weight:{400 if st['status'] == 'todo' else 700};color:{ink.get(st['status'], '#64748b')}'>"
                    f"{mark.get(st['status'], '&nbsp;<br>')}{H.escape(T(SHORT.get(st['label'], st['label'])))}</td>" for st in stages)
    return (f"<p style='margin:0 0 8px;font-weight:700;color:#0f172a'>{H.escape(_step(stages, T))}</p>"
            f"<table role='presentation' width='100%' style='border-collapse:collapse;width:100%;table-layout:fixed'><tr>{bars}</tr><tr>{names}</tr></table>")


def _support(T) -> tuple[str, str]:
    """(plain text, html) of the help block. The numbers come from SUPPORT_PHONE / SUPPORT_EMAIL; the defaults are placeholders."""
    phone, mail = settings.support_phone.strip(), settings.support_email.strip()
    lines = [(T("Helpline"), phone, "tel:" + re.sub(r"[^\d+]", "", phone)), (T("E-mail"), mail, "mailto:" + mail)]
    lines = [x for x in lines if x[1]]
    if not lines:
        return "", ""
    note = T("Demo contact details") if settings.support_is_demo else ""
    e = H.escape
    text = T("Need help?") + (f" ({note})" if note else "") + "\n" + "\n".join(f"  {k}: {v}" for k, v, _ in lines) + "\n"
    html = ("<div style='margin:22px 0 0;padding:14px 16px;border-radius:10px;background:#f0f9ff;border:1px solid #bae6fd;font-size:14px;line-height:1.7'>"
            f"<strong>{e(T('Need help?'))}</strong>" + "".join(
                f"<br>{e(k)}: " + (f"<strong>{e(v)}</strong>" if note else f"<a href='{e(href, quote=True)}' style='color:#0369a1;font-weight:700'>{e(v)}</a>")
                for k, v, href in lines)
            + (f"<br><span style='font-size:12px;color:#64748b'>{e(note)}</span>" if note else "") + "</div>")
    return text, html


class Part(NamedTuple):
    """One mail in one language, before it is put on the page."""
    lang: str
    subject: str
    text: str
    strap: str
    body: str
    footer: str


def _compose(parts: list[Part]) -> tuple[str, str, str]:
    """(subject, plain text, html): one mail, with each chosen language below the other under a single header."""
    parts = [p._replace(**{k: nice_dates(getattr(p, k), p.lang) for k in ("subject", "text", "body")}) for p in parts]
    subject = " / ".join([parts[0].subject] + [p.subject.removeprefix("Assura · ") for p in parts[1:]])
    text = f"\n\n{'-' * 40}\n\n".join(p.text for p in parts)
    rule = "<div style='margin:30px 0 24px;border-top:3px solid #bae6fd;font-size:0;line-height:0'>&nbsp;</div>"
    body = rule.join(f"<div lang='{p.lang}'>{p.body}</div>" for p in parts)
    return subject, text, _page([p.strap for p in parts], body, [p.footer for p in parts], parts[0].lang)


def _page(straps: list[str], body: str, footers: list[str], lang: str) -> str:
    strap, footer = "<br>".join(H.escape(x) for x in straps), "<br><br>".join(H.escape(x) for x in footers)
    return (f"<div lang='{lang}' style=\"background:#f1f5f9;padding:24px 12px;font-family:'Segoe UI','Nirmala UI',Latha,Arial,sans-serif\">"
            "<div style='max-width:600px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #e2e8f0'>"
            f"<div style='background:#0369a1;background:linear-gradient(135deg,#0ea5e9,#0369a1);color:#fff;padding:18px 24px'>{_brand()}"
            f"<div style='font-size:13px;opacity:.95'>{strap}</div></div>"
            f"<div style='padding:22px 24px;color:#0f172a'>{body}</div>"
            f"<div style='padding:14px 24px;background:#f8fafc;color:#64748b;font-size:12px;line-height:1.5'>{footer}</div></div></div>")


def _hello(T, name: str, para: str) -> str:
    return (f"<p style='font-size:15px;margin:0 0 6px'>{H.escape(T('Hello {name},', name=name))}</p>"
            f"<p style='font-size:15px;line-height:1.6;margin:0 0 4px'>{H.escape(para)}</p>")


def _history(s: Session, claim_id: int, T, lang: str) -> list[tuple[str, str]]:
    out, appealed = [], False
    for a in audit.trail(s, claim_id):
        if a.action == "claim_submitted":
            label = "Claim received"
        elif a.action == "state_change" and a.after in SHOWN_IN_HISTORY:
            label = STEP.get(a.after, a.after.title())
            if a.actor == "patient" and a.after == "REVIEWER_QUEUE":
                appealed, label = True, "You appealed: with a new reviewer"
            elif appealed:
                label = {"APPROVED": "Appeal accepted", "REJECTED": "Appeal not accepted"}.get(a.after, label)
        else:
            continue
        out.append((local_date(_when(a.ts), lang), T(label)))
    return out


def build(s: Session, row: ClaimRow, state: S, choice: str = "en") -> tuple[str, str, str]:
    """(subject, plain text, html) for one update, in the language or languages the patient chose."""
    return _compose([_claim_part(s, row, state, lang) for lang in CHOICES[choice]])


def _claim_part(s: Session, row: ClaimRow, state: S, lang: str) -> Part:
    T, e = translator(lang), H.escape
    card = claims.patient_card(row)
    pre = row.claim_type == "preauth"
    kind = T("Pre-authorization" if pre else "Claim")
    suffix, para = _headline(row, state, card, T)
    subject = re.sub(r"\s+", " ", f"Assura · {kind} #{row.id} {suffix}")
    pol = load().policies.get(claims.owner_policy(row), {})
    holder = row.patient or pol.get("holder_name") or T("Policyholder")
    stages = card["tracker"]["stages"]
    bd = claims._decided_breakdown(row)
    rej = claims.rejection_summary(row)
    clause = lambda cid: " " + T("[clause {id}]", id=cid) if cid else ""

    owner = {"Hospital": "the hospital", "TPA-AI": "Assura (automatic checks)", "Reviewer": "an insurance reviewer",
             "Insurer": "the insurer", "Patient": "you"}.get(row.owner, row.owner)
    cost = card.get("billed") or card.get("estimated_cost")
    rows = [("Reference", f"{kind} #{row.id}"), ("Patient", holder), ("Hospital", row.hospital),
            ("Policy", f"{row.policy_no or row.declared_policy_no}" + (f" · {pol['plan']}" if pol else "")),
            ("Insurer", card.get("provider_name")), ("Admission", card.get("admission_date")), ("Discharge", card.get("discharge_date")),
            ("Treatment", card.get("procedure") or card.get("diagnosis")),
            ("Estimated cost" if pre else "Amount billed", rs(cost) if cost else ""),
            ("Status now", T(STEP.get(state.value, state.value))), ("With", T(owner)),
            ("What happens next", T(row.pending_action or "")),
            ("Expected by", local_date(_when(row.sla_due_at), lang) if row.sla_due_at and state not in (S.REJECTED, S.SETTLEMENT) else ""),
            ("Last updated", local_date(_when(row.updated_at), lang))]
    rows = [(T(k), v) for k, v in rows if v]

    money: list[tuple[str, str]] = []
    disallowed: list[dict] = []
    if bd and state in (S.APPROVED, S.SETTLEMENT):
        money = ([(T("Cashless limit approved"), rs(bd["payable"]))] if pre else
                 [(T("Claimed"), rs(bd["claimed"])), (T("Insurer pays"), rs(bd["payable"])), (T("You pay"), rs(bd["patient_owes"]))])
        disallowed = [dict(d, reason=T(d["reason"])) for d in bd.get("disallowed") or []]
    reasons = [dict(r, title=T(r["title"]), detail=T(r["detail"])) for r in (rej or {}).get("reasons") or []]
    note = note_text((rej or {}).get("reviewer_note") or "", lang)
    hist = _history(s, row.id, T, lang)
    link = f"{settings.public_app_url.rstrip('/')}/patient/claims/{row.id}"
    help_text, help_html = _support(T)
    footer = T("This is an automatic update from Assura. The AI recommends; a person at the insurer makes every final decision. Please do not reply to this email.")

    # ---- plain text
    box = dict(done="x", current=">", rejected="X")
    t = [T("Hello {name},", name=holder), "", para, ""]
    t += [_step(stages, T), f"{T('Progress')}: " + "  >  ".join(f"[{box.get(st['status'], ' ')}] {T(st['label'])}" for st in stages), "",
          T("Follow it any time: {link}", link=link), ""]
    t += [f"{k}: {v}" for k, v in rows] + [""]
    if money:
        t += [T("Payment")] + [f"  {k}: {v}" for k, v in money] + [""]
    if disallowed:
        t += [T("Not covered in this claim")] + [f"  {d['item']} ({rs(d['amount'])}): {d['reason']}{clause(d['clause_id'])}" for d in disallowed] + [""]
    if reasons:
        t += [T("Why it was rejected")] + [f"  {r['title']}: {r['detail']}{clause(r['clause_id'])}" + (f"\n    \"{r['clause_text']}\"" if r.get("clause_text") else "") for r in reasons] + [""]
    if note:
        t += [T("Note from the reviewer")] + [f"  {x}" for x in note.split("\n")] + [""]
    if hist:
        t += [T("Timeline")] + [f"  {w} - {lbl}" for w, lbl in hist] + [""]
    if help_text:
        t += [help_text]
    text = "\n".join(t + [footer])

    # ---- html
    grey = lambda cid: f"<span style='color:#64748b'>{e(clause(cid))}</span>" if cid else ""
    body = [_hello(T, holder, para), _section(T("Progress"), _progress_bar(stages, T)),
            _button(link, T("Track my request" if pre else "Track my claim"))]
    if money:
        body.append(_section(T("Payment"), _table(money)))
    if disallowed:
        body.append(_section(T("Not covered in this claim"), "<ul style='margin:0;padding-left:18px'>" + "".join(
            f"<li style='margin:4px 0'>{e(d['item'])} ({e(rs(d['amount']))}): {e(d['reason'])}{grey(d['clause_id'])}</li>" for d in disallowed) + "</ul>"))
    if reasons:
        body.append(_section(T("Why it was rejected"), "".join(
            f"<div style='margin:0 0 10px;padding:10px 12px;border-left:4px solid #dc2626;background:#fef2f2'><strong>{e(r['title'])}</strong><br>{e(r['detail'])}{grey(r['clause_id'])}"
            + (f"<br><em style='color:#475569'>&ldquo;{e(r['clause_text'])}&rdquo;</em>" if r.get("clause_text") else "") + "</div>" for r in reasons)))
    if note:
        body.append(_section(T("Note from the reviewer"), f"<p style='margin:0'>{e(note).replace(chr(10), '<br>')}</p>"))
    body.append(_section(T("Details"), _table(rows)))
    if hist:
        body.append(_section(T("Timeline"), _table(hist)))
    body.append(help_html)
    return Part(lang, subject, text, f"{kind} #{row.id} · {suffix}", "".join(body), footer)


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
            to, patient_id = _holder(claims.owner_policy(row))
            subject, text, page = build(s, row, S(state_value), mail_language(s, patient_id))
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
def build_policy(policy_no: str, name: str, choice: str = "en") -> Optional[tuple[str, str, str]]:
    """(subject, plain text, html) confirming a bought policy, or None if it does not exist."""
    p = load().policies.get(policy_no)
    return _compose([_policy_part(p, policy_no, name, lang) for lang in CHOICES[choice]]) if p else None


def _policy_part(p: dict, policy_no: str, name: str, lang: str) -> Part:
    T = translator(lang)
    prov = load().providers.get(p["provider"], {}).get("name", "")
    terms = claims.policy_terms(p)
    with Session(models.engine) as s:
        row = s.exec(select(models.PurchasedPolicy).where(models.PurchasedPolicy.policy_no == policy_no)).first()
    premium = rs(row.premium if row else 0)
    ped = ", ".join(T(x) for x in p.get("declared_ped") or []) or T("None declared")
    link = f"{settings.public_app_url.rstrip('/')}/patient/policies/{policy_no}"
    rows = [("Policy number", policy_no), ("Plan", p["plan"]), ("Insurer", prov), ("Policy holder", p["holder_name"]),
            ("Date of birth", p["dob"]), ("Sum insured", rs(p["sum_insured"])), ("Yearly premium", T("{amt} (demo: nothing was charged)", amt=premium)),
            ("Valid", T("{start} to {end}", start=p["period_start"], end=p["period_end"])), ("Declared pre-existing conditions", ped)]
    rows = [(T(k), v) for k, v in rows]
    subject = "Assura · " + T("Your policy {no} is active", no=policy_no)
    para = T("Thank you for choosing Assura. Your {plan} policy is active from {date}.", plan=p["plan"], date=p["period_start"])
    keep = ("Room rent", "ICU", "Co-payment", "Cashless treatment")
    benefits = [(T(b["label"]), T(b["value"])) for b in terms["benefits"] if b["label"] in keep]
    waits = [(T(w["label"]), T(w["value"])) for w in terms["waiting_periods"]]
    help_text, help_html = _support(T)
    footer = T("This is a demo with synthetic data. Please do not reply to this email.")
    t = [T("Hello {name},", name=name), "", para, ""] + [f"{k}: {v}" for k, v in rows] + ["", T("Key benefits")] + [f"  {k}: {v}" for k, v in benefits] \
        + ["", T("Waiting periods (counted from the start date)")] + [f"  {k}: {v}" for k, v in waits] \
        + ["", T("See the full policy, wording and cashless hospitals: {link}", link=link), ""] + ([help_text] if help_text else []) + [footer]
    body = (_hello(T, name, para) + _button(link, T("View my policy")) + _section(T("Your policy"), _table(rows))
            + _section(T("Key benefits"), _table(benefits)) + _section(T("Waiting periods"), _table(waits)) + help_html)
    return Part(lang, subject, "\n".join(t), f"{T('Policy confirmation')} · {policy_no}", body, footer)


def deliver_policy(policy_no: str, to: str, name: str) -> Optional[int]:
    """Build, send and log the purchase confirmation (claim_id 0: it belongs to no claim). Never raises."""
    try:
        with Session(models.engine) as s:
            lang = mail_language(s, _holder(policy_no)[1])
        built = build_policy(policy_no, name, lang)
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
