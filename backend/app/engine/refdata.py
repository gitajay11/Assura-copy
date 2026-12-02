"""Loads the rule pack and reference data once. Pure data access, no decisions."""
import csv
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

APP = Path(__file__).resolve().parents[1]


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
                   policies={p["policy_no"]: p for p in pol}, providers={p["id"]: p for p in prov},
                   hospitals={h["name"].lower(): h for h in hos}, los=los, benchmarks=bench)
