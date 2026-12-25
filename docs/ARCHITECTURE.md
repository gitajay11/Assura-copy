# Assura architecture

Assura is a cashless-claims copilot. The LLM **reads** documents; deterministic code **decides**; a human **finalizes**.
All data is synthetic.

## 1. System architecture

```mermaid
flowchart TB
  subgraph FE["Frontend: React 18 + Vite + Tailwind"]
    H[Hospital portal]
    P[Patient portal]
    I[Insurer console]
    T[Track my claim]
  end
  API["FastAPI REST API<br/>role-scoped endpoints, signed tokens"]
  subgraph BE["Backend services (Python 3.12)"]
    CS[Claim service<br/>lifecycle, audit, tracker]
    RE[Rule engines<br/>coverage, payable, billing, LOS, necessity]
    EX[Extraction<br/>ingest, classify, extract, merge]
    LG[LLM gateway<br/>disk cache, retry, fallback]
  end
  DB[(SQLite<br/>claims, audit, messages)]
  PD[(Policy data<br/>rules.yaml, clauses.json, CSV)]
  UP[(Uploaded files)]
  GQ{{Groq API<br/>gpt-oss-120b/20b, Qwen vision}}
  H & P & I & T --> API
  API --> CS & RE & EX
  CS --> DB
  RE --> PD
  EX --> UP
  EX --> LG --> GQ
```

## 2. Data pipeline (one claim packet)

```mermaid
flowchart TB
  A[1 Hospital uploads packet<br/>provider, policy number, files] --> B[2 Ingest and classify<br/>text layer or page images, keyword rules]
  B --> C[3 LLM extraction<br/>value, confidence, quote per field]
  C --> D[4 Verify and merge<br/>quote check, scan cap, cross-document conflicts]
  D --> E[5 Rule engines<br/>completeness, R01-R12, payable, billing, LOS, necessity]
  E --> F[6 Aggregator<br/>recommendation, confidence, risk, needs reviewer]
  F --> G[7 State machine and audit trail]
  G --> R[8 Human reviewer<br/>approve, query, reject]
  R --> V[9 Status views<br/>hospital, patient, insurer]
  R -. query .-> A
```

| Step | Code | Notes |
|---|---|---|
| 2 | `extract/ingest.py`, `classify.py` | pdfplumber text layer; PyMuPDF renders scans to images; keyword heuristic, LLM only for scans |
| 3 | `extract/extract.py`, `llm.py` | JSON mode; vision model for images; every call cached on disk by content hash |
| 4 | `extract/pipeline.py` | quote must occur in the text; scan-read fields capped at 0.75; conflicts flagged |
| 5 | `engine/*` | pure functions; each rule result carries clause id, quoted clause text, evidence, confidence |
| 6 | `engine/aggregate.py` | AI never finalizes a rejection; reviewer routing thresholds in `rules.yaml` |
| 7 | `claims.py`, `audit.py`, `tracker.py` | one function changes state, and it always writes an audit event |

## 3. Claim state machine

```mermaid
stateDiagram-v2
  [*] --> SUBMITTED
  SUBMITTED --> DOCS_CHECK
  DOCS_CHECK --> INCOMPLETE: documents missing
  INCOMPLETE --> AWAITING_HOSPITAL
  DOCS_CHECK --> AI_REVIEW
  AWAITING_HOSPITAL --> AI_REVIEW: hospital resubmits
  AI_REVIEW --> REVIEWER_QUEUE
  REVIEWER_QUEUE --> QUERY_RAISED
  QUERY_RAISED --> AWAITING_HOSPITAL
  REVIEWER_QUEUE --> APPROVED
  REVIEWER_QUEUE --> REJECTED
  REJECTED --> REVIEWER_QUEUE: patient appeals once, a different reviewer decides
  APPROVED --> SETTLEMENT: discharge claims only
```

A pre-authorization ends at `APPROVED` (a cashless limit is issued); it has no settlement stage.

While a claim is in `REVIEWER_QUEUE` the insurer has the IRDAI time limit (`irdai_hours` in `rules.yaml`: 1 hour for a
pre-authorization, 3 hours for a discharge), counted from the hospital's last upload. An appeal has 24 hours.

## 4. Functionality by actor

| Actor | Functions |
|---|---|
| Hospital | sign in; raise a pre-authorization or discharge claim (provider, policy number verified live, documents); answer queries and upload missing documents; dashboard with search, filters, sort, CSV export; see settlement split and rejection reasons |
| Insurer (per provider) | sign in; review queue; AI recommendation with confidence, risk, explanation; rule results with quoted clauses; flags; extracted data; approve / query / reject (override needs a reason; optional note for the patient); release settlement; audit trail |
| Patient | sign in with email or mobile; policies and cover used; claims grouped Active / Completed / Rejected; status tracker; documents the hospital submitted; estimate before approval; rejection reasons; track without signing in (policy number + date of birth) |
| System | document extraction; coverage checks; completeness; billing audit (duplicates, inflation, totals, prescription cross-check, bill vs pre-auth estimate); length-of-stay and medical-necessity checks against a guideline table; policy-document check; delay reasons from SLAs |

## 5. API

Auth: `Authorization: Bearer <token>` from the matching login endpoint. A token of one role is rejected by the others.

| Group | Endpoints |
|---|---|
| Public | `GET /providers`, `POST /patient/lookup`, `GET /patient/claims/{id}`, `GET /claims/{id}/patient-message?lang=`, `GET /health` |
| Hospital | `POST /hospital/login`, `GET /hospital/me`, `GET /hospital/notifications`, `GET /hospital/claims`, `GET /hospital/claims/{id}`, `POST /hospital/policy-check`, `POST /hospital/claims`, `POST /hospital/claims/{id}/documents`, `GET /hospital/documents/{claim}/{doc}`, `GET /hospital/samples`, `POST /hospital/samples/{id}/submit` |
| Insurer | `POST /insurer/login`, `GET /insurer/me`, `GET /insurer/analytics?days=`, `GET /insurer/notifications`, `GET /claims`, `GET /claims/{id}`, `POST /claims/{id}/process`, `/documents`, `/decision`, `/settle`, `GET /claims/{id}/tracker`, `/audit`, `/documents/{doc}/file`, `GET /demo/packets`, `POST /demo/packets/{id}/submit` |
| Patient | `POST /patient/login`, `GET /patient/me`, `GET /patient/me/notifications`, `GET /patient/me/claims`, `GET /patient/me/claims/{id}`, `GET /patient/me/claims/{id}/files/{name}` |

## 6. Data stores

| Store | Holds |
|---|---|
| `backend/assura.db` (SQLite) | claims, documents (extracted JSON), rule results, flags, audit events, messages |
| `backend/uploads/<claim id>/` | the files the hospital uploaded |
| `backend/llm_cache/` | every LLM answer keyed by a hash of model and prompt (committed, so tests and the demo run offline) |
| `backend/app/policy/` | `rules.yaml` (rule pack), `clauses.json` (quoted clauses), `policy.pdf` |
| `backend/app/data/` | `policies.json`, `providers.json`, `hospitals.json`, `los_guidelines.csv`, `benchmarks.csv`, `*_users.json` (password hashes) |

## 7. External services

| Service | Used for | Where |
|---|---|---|
| Groq API (free tier) | text extraction and Hindi phrasing (`openai/gpt-oss-120b`, fallback `gpt-oss-20b`); reading scans and handwriting (`qwen/qwen3.8-27b`) | only through `app/llm.py` |

Nothing else leaves the machine. With a warm cache the system makes no network calls.
