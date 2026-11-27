"""Shared test helpers: packet files, demo accounts, and a claim-raising shortcut."""
from pathlib import Path

PACKETS = Path(__file__).resolve().parents[2] / "data" / "packets"

# (login id, password, hospital name) - mirrors scripts/generate_users.py
HOSP = {
    "sunrise": ("assura@sunrise.com", "Sunrise#2026", "Sunrise Multispeciality Hospital, Pune"),
    "lotus": ("assura@lotuscare.com", "Lotus#2026", "Lotus Care Hospital, Bengaluru"),
    "medplus": ("assura@medplus.com", "Medplus#2026", "MedPlus City Hospital, Hyderabad"),
    "green": ("assura@greenvalley.com", "Greenvalley#2026", "Green Valley Nursing Home, Nashik"),
}
# (login id, password, provider name)
INS = {
    "arogya": ("assura@arogyashield.com", "ArogyaShield#2026", "Arogya Shield Health Insurance"),
    "jeevan": ("assura@jeevancare.com", "JeevanCare#2026", "Jeevan Care Insurance Co."),
}
# provider + policy a hospital would type for each packet (policy master assigns providers alternately)
FORM = {
    "p01": ("arogya", "ASR-HLT-24-0101"), "p03": ("arogya", "ASR-HLT-23-0103"), "p07": ("arogya", "ASR-HLT-22-0107"),
    "p13": ("arogya", "ASR-HLT-21-0113"), "p14": ("arogya", "ASR-HLT-24-0101"), "p02": ("jeevan", "ASR-HLT-21-0102"),
    "p04": ("jeevan", "ASR-HLT-23-0104"), "p05": ("arogya", "ASR-HLT-25-0105"), "p11": ("arogya", "ASR-HLT-23-0111"),
}


def files_of(slug, skip=()):
    folder = next(PACKETS.glob(f"{slug}_*"))
    return [("files", (p.name, p.read_bytes())) for p in folder.iterdir()
            if p.suffix in (".pdf", ".jpg") and p.stem not in skip]


def hospital_headers(client, key="sunrise"):
    r = client.post("/hospital/login", json={"login_id": HOSP[key][0], "password": HOSP[key][1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def insurer_headers(client, key="arogya"):
    r = client.post("/insurer/login", json={"login_id": INS[key][0], "password": INS[key][1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def raise_claim(client, headers, slug, skip=(), **override):
    """A hospital raises the packet through the real portal endpoint."""
    prov, pol = FORM[slug]
    return client.post("/hospital/claims", headers=headers, data={"provider": prov, "policy_no": pol, **override},
                       files=files_of(slug, skip))


PATIENT = {   # key -> (email, mobile, password, name)
    "anita": ("anita.deshmukh@example.com", "9000000101", "Anita#2026", "Anita Deshmukh"),
    "suresh": ("suresh.iyer@example.com", "9000000102", "Suresh#2026", "Suresh Iyer"),
    "kavita": ("kavita.joshi@example.com", "9000000105", "Kavita#2026", "Kavita Joshi"),
    "vikram": ("vikram.rao@example.com", "9000000104", "Vikram#2026", "Vikram Rao"),
    "manoj": ("manoj.gupta@example.com", "9000000111", "Manoj#2026", "Manoj Gupta"),
}


def patient_headers(client, key="anita", by="email"):
    email, mobile, pw, _ = PATIENT[key]
    r = client.post("/patient/login", json={"identifier": email if by == "email" else mobile, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}

def packet(slug):
    """(ground truth, folder) of any packet, including the q* pre-authorization ones."""
    import json
    folder = next(PACKETS.glob(f"{slug}_*"))
    return json.loads((folder / "ground_truth.json").read_text(encoding="utf-8")), folder


def raise_packet(client, headers, slug, **override):
    """Raise any packet through the hospital portal with the provider/policy/type taken from its ground truth."""
    from app.engine.refdata import load
    truth, folder = packet(slug)
    pol = truth["claim"]["policy_no"]
    data = {"provider": load().policies[pol]["provider"], "policy_no": pol, "claim_type": truth["claim_type"], **override}
    files = [("files", (p.name, p.read_bytes())) for p in folder.iterdir() if p.suffix in (".pdf", ".jpg")]
    return client.post("/hospital/claims", headers=headers, data=data, files=files)