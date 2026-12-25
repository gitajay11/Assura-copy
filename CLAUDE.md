# Assura — AI Cashless Claims, Discharge & Claim-Status Copilot

Hackathon build (7h, solo). Synthetic data only. Decision support — a human finalizes.

## Principles
- LLM extracts/explains; the rules engine decides. Never let the LLM make a final coverage decision.
- Every RuleResult carries clause_id + quoted clause text + evidence + confidence.
- AI recommends, human reviewer finalizes. Every state change writes an AuditEvent.
- Cache all LLM calls on disk by content hash. Tests must run offline from the cache.
- Keep functions pure and small; one test per planted scenario in backend/tests/test_scenarios.py.
- Demo-critical path first; no features outside minimum scope until it is green.

## LLM provider
Groq (free tier), not Claude. Key in `backend/.env` as GROQ_API_KEY (never commit/print).
- Text/extraction: GROQ_TEXT_MODEL (default llama-3.3-70b-versatile), JSON mode.
- Vision (scans): GROQ_VISION_MODEL (default meta-llama/llama-4-scout-17b-16e-instruct).
- Free tier is rate limited: always go through `app/llm.py` (cache + retry/backoff).

## Stack
Python 3.12 + FastAPI + SQLModel/SQLite; React + Vite + Tailwind + shadcn/ui (frontend/).

## Layout
backend/app/{main,config,schemas,models,llm,audit,tracker,explain}.py
backend/app/{extract,engine,policy,data}/   backend/tests/
frontend/src/pages/   data/packets/   scripts/

## Commands (from D:\Assura\backend)
- Run: `.venv\Scripts\python -m uvicorn app.main:app --reload`
- Test: `.venv\Scripts\python -m pytest`

## Claim state machine
SUBMITTED → DOCS_CHECK → (INCOMPLETE → AWAITING_HOSPITAL) → AI_REVIEW → REVIEWER_QUEUE
→ (QUERY_RAISED → AWAITING_HOSPITAL → AI_REVIEW) | APPROVED → SETTLEMENT | REJECTED → (patient appeals once → REVIEWER_QUEUE, a different reviewer decides)
