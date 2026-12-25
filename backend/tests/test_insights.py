"""IRDAI time limits, the insurer's analytics report and the notification bell."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import event
from sqlmodel import Session, select

from app import analytics, models
from app.fmt import rs
from app.models import AuditEvent, ClaimRow
from app.schemas import ClaimState as S
from app.tracker import aware, irdai_hours, sla_due, tracker
from helpers import hospital_headers, insurer_headers, patient_headers, raise_claim

NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)


def decide(client, i, cid, action, who="Asha Rao", **extra):
    r = client.post(f"/claims/{cid}/decision", headers=i, json=dict(action=action, reviewer=who, confirm_high_risk=True, reason="checked", **extra))
    assert r.status_code == 200, r.text
    return r.json()


def shift(cid, **delta):
    """Move a claim's whole history into the past."""
    d = timedelta(**delta)
    with Session(models.engine) as s:
        row = s.get(ClaimRow, cid)
        row.created_at, row.sla_due_at = aware(row.created_at) - d, aware(row.sla_due_at) - d if row.sla_due_at else None
        s.add(row)
        for e in s.exec(select(AuditEvent).where(AuditEvent.claim_id == cid)):
            e.ts = aware(e.ts) - d
            s.add(e)
        s.commit()


def test_the_hospital_list_reads_the_database_a_fixed_number_of_times(client):
    """One query per claim made the list take nine seconds on a remote database."""
    h, seen = hospital_headers(client), []
    count = lambda *a: seen.append(a[2])
    ids = [raise_claim(client, h, p).json()["id"] for p in ("p01", "p05", "p01")]
    event.listen(models.engine, "before_cursor_execute", count)
    try:
        rows = client.get("/hospital/claims", headers=h).json()
        assert len(seen) <= 4
    finally:
        event.remove(models.engine, "before_cursor_execute", count)
    assert {r["id"] for r in rows} >= set(ids)
    for r in rows:                      # each claim keeps its own documents, messages and history
        assert r["documents"] and r["history"] and r == client.get(f"/hospital/claims/{r['id']}", headers=h).json()


def test_indian_amounts():
    assert [rs(x) for x in (0, 999, 1000, 102630, 10000000, 86000.4)] == ["Rs. 0", "Rs. 999", "Rs. 1,000", "Rs. 1,02,630", "Rs. 1,00,00,000", "Rs. 86,000"]


def test_the_reviewer_has_one_hour_for_a_preauth_and_three_for_a_discharge():
    assert (irdai_hours("preauth"), irdai_hours("discharge")) == (1, 3)
    got = NOW - timedelta(minutes=20)
    assert sla_due(S.REVIEWER_QUEUE, NOW, "preauth", got) == got + timedelta(hours=1)
    assert sla_due(S.REVIEWER_QUEUE, NOW, "discharge", got) == got + timedelta(hours=3)
    assert sla_due(S.REVIEWER_QUEUE, NOW, "discharge") == NOW + timedelta(hours=24)          # an appeal
    assert sla_due(S.AWAITING_HOSPITAL, NOW, "discharge", got) == NOW + timedelta(hours=72)  # the hospital's own time


def test_a_delay_under_a_day_is_told_in_hours():
    late = lambda **d: tracker(S.REVIEWER_QUEUE, NOW - timedelta(**d), [], "", NOW)["delay_reason"]
    assert late(hours=5).startswith("Overdue by 5 hour(s) while") and late(minutes=3).startswith("Overdue by 1 hour(s)")
    assert late(hours=49).startswith("Overdue by 2 day(s)") and late(hours=-1) == ""


def test_the_clock_starts_when_the_hospital_sends_and_restarts_when_it_replies(client):
    h, i = hospital_headers(client), insurer_headers(client)
    c = raise_claim(client, h, "p01").json()
    with Session(models.engine) as s:
        sent = lambda: aware(s.exec(select(AuditEvent).where(AuditEvent.claim_id == c["id"], AuditEvent.action.in_(["claim_submitted", "documents_added"]))
                                    .order_by(AuditEvent.id.desc())).first().ts)
        due = lambda: datetime.fromisoformat(client.get("/claims", headers=i).json()[0]["sla_due_at"])
        first = sent()
        assert due() == first + timedelta(hours=3)
        decide(client, i, c["id"], "query", query_text="Send the first consultation note")
        from helpers import files_of
        assert client.post(f"/hospital/claims/{c['id']}/documents", headers=h, files=files_of("p01")[:1]).status_code == 200
        s.expire_all()
        assert sent() > first and due() == sent() + timedelta(hours=3)


def test_analytics_counts_time_money_and_agreement(client):
    h, i = hospital_headers(client), insurer_headers(client)
    empty = client.get("/insurer/analytics", headers=i).json()
    assert empty["claims"] == 0 and empty["ai"]["agreed_pct"] is None and empty["time_limits"][0]["in_time_pct"] is None
    ok, late, bad = (raise_claim(client, h, p).json()["id"] for p in ("p01", "p01", "p05"))
    d = decide(client, i, ok, "approve")
    decide(client, i, bad, "reject", patient_note="Waiting period")
    shift(late, hours=4)                                    # nobody answered it within 3 hours
    a = client.get("/insurer/analytics", headers=i).json()
    assert (a["claims"], a["waiting"], a["approved"], a["rejected"]) == (3, 1, 1, 1)
    bd = d["evaluation"]["decision"]["breakdown"]
    assert a["money"] == dict(claims=1, claimed=round(bd["claimed"]), payable=round(bd["payable"]), not_covered=round(bd["claimed"] - bd["payable"]))
    assert sum(x["amount"] for x in a["deductions"]) == a["money"]["not_covered"]
    t = next(x for x in a["time_limits"] if x["kind"] == "discharge")
    assert (t["answered"], t["in_time"], t["waiting_late"], t["in_time_pct"]) == (2, 2, 1, 67)
    assert a["rejections"] == [dict(reason="Waiting period for this treatment", claims=1)]
    assert a["ai"]["decisions"] == 2 and a["ai"]["agreed_pct"] == 100
    assert a["weeks"][-1]["received"] >= 2 and a["weeks"][-1]["answered"] == 2 and len(a["weeks"]) == 8
    assert a["hospitals"][0]["claims"] == 3


def test_going_against_the_ai_lowers_the_agreement(client):
    h, i = hospital_headers(client), insurer_headers(client)
    cid = raise_claim(client, h, "p05").json()["id"]
    decide(client, i, cid, "approve")
    assert client.get("/insurer/analytics", headers=i).json()["ai"] == dict(decisions=1, agreed=0, agreed_pct=0)


def test_an_answer_after_the_limit_is_late_and_an_appeal_is_not_timed():
    ev = lambda action, mins, after="", actor="reviewer:A": AuditEvent(claim_id=1, actor=actor, action=action, after=after, ts=NOW + timedelta(minutes=mins))
    got = analytics.answers([ev("claim_submitted", 0, actor="hospital"), ev("state_change", 30, "QUERY_RAISED"), ev("documents_added", 60, actor="hospital"),
                             ev("state_change", 300, "REJECTED"), ev("appeal_raised", 400, actor="patient"), ev("state_change", 900, "APPROVED")])
    assert [x["minutes"] for x in got] == [30, 240, None]


def test_analytics_is_private_to_the_insurer_and_follows_the_period(client):
    h, i = hospital_headers(client), insurer_headers(client)
    cid = raise_claim(client, h, "p01").json()["id"]
    assert client.get("/insurer/analytics").status_code == 401 and client.get("/insurer/analytics", headers=h).status_code in (401, 403)
    assert client.get("/insurer/analytics", headers=insurer_headers(client, "jeevan")).json()["claims"] == 0
    shift(cid, days=40)
    assert client.get("/insurer/analytics?days=30", headers=i).json()["claims"] == 0
    assert client.get("/insurer/analytics?days=90", headers=i).json()["claims"] == 1


def test_each_portal_hears_only_about_its_own_claims(client):
    h, i, p = hospital_headers(client), insurer_headers(client), patient_headers(client, "kavita")
    cid = raise_claim(client, h, "p05").json()["id"]
    codes = lambda url, who: [x["code"] for x in client.get(url, headers=who).json()]
    assert codes("/insurer/notifications", i) == ["REVIEWER_QUEUE"] and codes("/hospital/notifications", h) == []
    decide(client, i, cid, "reject", patient_note="Waiting period")
    assert codes("/hospital/notifications", h) == ["REJECTED"]
    assert codes("/patient/me/notifications", p) == ["REJECTED", "REVIEWER_QUEUE", "DOCS_CHECK"]
    client.post(f"/patient/me/claims/{cid}/appeal", headers=p, data={"reason": "It followed an accident, so please look again."})
    assert codes("/insurer/notifications", i)[0] == "APPEAL"
    shift(cid, days=2)
    assert "LATE" in codes("/insurer/notifications", i)
    for url, who in [("/insurer/notifications", insurer_headers(client, "jeevan")), ("/hospital/notifications", hospital_headers(client, "lotus")),
                     ("/patient/me/notifications", patient_headers(client, "anita"))]:
        assert client.get(url, headers=who).json() == []
    assert client.get("/patient/me/notifications").status_code == 401


def test_the_ai_summary_has_no_internal_codes(client):
    h, i = hospital_headers(client), insurer_headers(client)
    for slug in ("p01", "p05", "p03"):
        cid = raise_claim(client, h, slug).json()["id"]
        text = client.get(f"/claims/{cid}", headers=i).json()["evaluation"]["decision"]["explanation"]
        assert "_" not in text and "R0" not in text and "Rs." not in text.replace("Rs. ", ""), text
