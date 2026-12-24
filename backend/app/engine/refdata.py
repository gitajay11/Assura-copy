"""Loads the rule pack and reference data once. Pure data access, no decisions."""
import copy
import csv
import json
import weakref
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

APP = Path(__file__).resolve().parents[1]


# Bought policies already read, per database engine (tests swap engines). A bought policy never changes after purchase, so one
# read is enough; on a remote Postgres every extra query costs a visible part of a second.
_BOUGHT: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


class PolicyBook(dict):
    """The policy master: the seeded policies, plus policies patients bought in the portal (kept in the database).
    Lookups by policy number fall through to the database on a miss, so every caller sees purchased policies too."""

    def _bought(self, no):
        if not isinstance(no, str) or not no:
            return None
        import json as _json
        from sqlmodel import Session, select
        from .. import models                    # looked up at call time so tests can swap the engine
        seen = _BOUGHT.setdefault(models.engine, {})
        if no in seen:
            return copy.deepcopy(seen[no])
        with Session(models.engine) as s:
            r = s.exec(select(models.PurchasedPolicy).where(models.PurchasedPolicy.policy_no == no)).first()
        if not r:
            return None
        seen[no] = dict(policy_no=r.policy_no, provider=r.provider, holder_name=r.holder_name, dob=r.dob, gender=r.gender,
                    plan=r.plan, inception_date=r.inception_date, period_start=r.period_start, period_end=r.period_end,
                    sum_insured=r.sum_insured, si_utilized=0, declared_ped=_json.loads(r.declared_ped or "[]"))
        return copy.deepcopy(seen[no])

    def get(self, key, default=None):
        return dict.get(self, key) or self._bought(key) or default

    def __contains__(self, key):
        return dict.__contains__(self, key) or self._bought(key) is not None

    def __missing__(self, key):
        v = self._bought(key)
        if v is None:
            raise KeyError(key)
        return v


@dataclass(frozen=True)
class RefData:
    rules: dict            # parsed rules.yaml
    rule_by_id: dict       # rule id -> rule dict
    clauses: dict          # clause_id -> clause dict
    policies: dict         # policy_no -> policy record (includes `provider` id)
    providers: dict        # provider id -> {id, name, short, code}
    hospitals: dict        # lower-cased name -> hospital record
    los: list              # los_guidelines rows (keywords split into a list, ints parsed)
    benchmarks: list       # benchmark rows (keywords split, prices parsed)

    def _plan(self, policy: Optional[dict]) -> dict:
        """The override block of the policy's plan (empty for Gold, which is the base pack)."""
        return (self.rules.get("plans") or {}).get((policy or {}).get("plan"), {})

    def rule(self, rule_id: str, policy: Optional[dict] = None) -> dict:
        """A rule's parameters as they apply to this policy's plan."""
        base = self.rule_by_id[rule_id]
        extra = self._plan(policy).get("rules", {}).get(rule_id)
        return {**base, **extra} if extra else base

    def clause_text(self, clause_id: str, policy: Optional[dict] = None) -> str:
        """Clause wording; a plan's own wording where its numbers differ from the base text."""
        own = self._plan(policy).get("clause_text", {}).get(clause_id)
        if own:
            return own
        c = self.clauses.get(clause_id)
        return c["text"] if c else ""


def _csv(name: str) -> list[dict]:
    with (APP / "data" / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _evidence(spec: str) -> list[tuple[str, list[str]]]:
    """'symptoms:pain|fever;investigation:usg|ct' -> [('symptoms', ['pain','fever']), ('investigation', [...])]"""
    out = []
    for group in filter(None, (g.strip() for g in spec.split(";"))):
        label, _, terms = group.partition(":")
        out.append((label.strip(), [t.strip().lower() for t in terms.split("|") if t.strip()]))
    return out


@lru_cache(maxsize=1)
def load() -> RefData:
    rules = yaml.safe_load((APP / "policy" / "rules.yaml").read_text(encoding="utf-8"))
    clauses = json.loads((APP / "policy" / "clauses.json").read_text(encoding="utf-8"))["clauses"]
    pol = json.loads((APP / "data" / "policies.json").read_text(encoding="utf-8"))["policies"]
    hos = json.loads((APP / "data" / "hospitals.json").read_text(encoding="utf-8"))["hospitals"]
    los = [dict(r, keywords=[k.strip().lower() for k in r["keywords"].split(";")],
                min_los=int(r["min_los"]), typical_los=int(r["typical_los"]), max_los=int(r["max_los"]),
                evidence=_evidence(r.get("evidence", "")))
           for r in _csv("los_guidelines.csv")]
    bench = [dict(r, keywords=[k.strip().lower() for k in r["keywords"].split(";")],
                  typical_min=float(r["typical_min"]), typical_max=float(r["typical_max"]))
             for r in _csv("benchmarks.csv")]
    prov = json.loads((APP / "data" / "providers.json").read_text(encoding="utf-8"))["providers"]
    return RefData(rules=rules, rule_by_id={r["id"]: r for r in rules["rules"]},
                   clauses={c["clause_id"]: c for c in clauses},
                   policies=PolicyBook({p["policy_no"]: p for p in pol}), providers={p["id"]: p for p in prov},
                   hospitals={h["name"].lower(): h for h in hos}, los=los, benchmarks=bench)
