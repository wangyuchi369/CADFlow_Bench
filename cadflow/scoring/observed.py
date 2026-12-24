"""Point scores over assessed units/items, retaining the full-evidence result.

Functional vetoes operate on whole units. An unresolved unit is excluded from
the denominator; a confirmed failure stays in it, even with other unknowns.
"""
from __future__ import annotations

from .protocol import summarize, validate_contract
from .profiles import aggregate_components, aggregation_metadata
from .category_gate import PROFILES as CATEGORY_PROFILES, gate_components

POLICY = "cad.exclude_unknown_units.v1"


def aggregate_observed(contract, summary):
    validate_contract(contract)
    if summary.get("task_id") != contract["task_id"] or summary.get("schema") != contract["schema"]:
        raise ValueError("Aggregation task/schema mismatch")
    values = summary.get("rubric_scores", {})
    if set(values) != {r["id"] for r in contract["rubrics"]}:
        raise ValueError("Aggregation must preserve every rubric, including unknowns")
    # Derive states from the validated judgments, not a caller-supplied list of
    # pass/fail units. summarize also rejects invalid binary/ordinal values.
    strict = summarize(contract, {("rubric", rid): {"score": score}
                                  for rid, score in values.items()})
    units = strict["components"]["functional"]["units"]
    known_units = [u for u in units if u["state"] != "unknown"]
    denominator = 100 if len(known_units) == len(units) else sum(u["weight"] for u in known_units)
    numerator = sum(u["weight"] for u in known_units if u["state"] == "pass")
    components = {"functional": {
        "score_100": 100 * numerator / denominator if denominator else None,
        "assessed_weight": denominator, "planned_weight": 100,
        "coverage": denominator / 100,
        "assessed_units": len(known_units), "planned_units": len(units),
        "excluded_units": [u["id"] for u in units if u["state"] == "unknown"],
        "failed_units": [u["id"] for u in units if u["state"] == "fail"],
    }}
    for component in ("engineering", "visual"):
        rubrics = [r for r in contract["rubrics"] if r["component"] == component]
        known = [r for r in rubrics if values[r["id"]] is not None]
        denominator = 100 if len(known) == len(rubrics) else sum(r["weight"] for r in known)
        numerator = sum(r["weight"] * values[r["id"]] / 3 for r in known)
        components[component] = {
            "score_100": 100 * numerator / denominator if denominator else None,
            "assessed_weight": denominator, "planned_weight": 100,
            "coverage": denominator / 100,
            "assessed_rubrics": len(known), "planned_rubrics": len(rubrics),
            "excluded_rubrics": [r["id"] for r in rubrics if values[r["id"]] is None],
        }
    missing_components = [c for c, row in components.items() if row["score_100"] is None]
    score = (aggregate_components(contract, {c: row["score_100"] for c, row in components.items()})
             if not missing_components else None)
    ungated_score = score
    gate = strict.get('critical_gate')
    gated_components = None
    if contract.get('scoring_profile') in CATEGORY_PROFILES:
        gated_components = gate_components(components, gate)
        score = (aggregate_components(contract, {c: r['score_100'] for c, r in gated_components.items()})
                 if all(r['score_100'] is not None for r in gated_components.values()) else None)
    elif gate and score is not None:
        score = min(score, gate['cap_100']) if gate['cap_100'] is not None else None
    if strict["score_100"] is not None:
        score = strict["score_100"]
    admission = strict['admission']
    if admission['status'] == 'evaluation_error':
        score = None
    known = sum(v is not None for v in values.values())
    return {
        "policy": POLICY, "task_id": contract["task_id"],
        "admission": admission,
        "status": ("evaluation_error" if admission["status"] == "evaluation_error" else "available" if score is not None else "insufficient_component_coverage"
                   if missing_components else "unresolved_critical_gate"),
        "score_100": score, "components": components,
        **({'gated_components': gated_components} if gated_components is not None else {}),
        **aggregation_metadata(contract),
        "rubrics_known": known, "rubrics_planned": len(values),
        "rubric_coverage": known / len(values),
        "missing_components": missing_components,
        "full_evidence_score_100": strict["score_100"],
        "lower_bound": strict["lower_bound"], "upper_bound": strict["upper_bound"],
        **({'ungated_score_100': ungated_score, 'critical_gate': gate} if gate else {}),
    }
