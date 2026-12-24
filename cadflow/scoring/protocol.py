"""Binary F, ordinal E/V records, frozen evidence and category gates."""
import math
from pathlib import Path
from . import SCHEMA
from .profiles import PROFILE, POLICY, SCALE_POLICY, QUALITY_FIELDS, aggregate_components, aggregation_metadata
from .category_gate import validate_gate, apply_gate
from .plan import validate_plan
from .evidence import evidence_receipt
from .routes import validate_routes, track_summary


def validate_contract(contract):
    if contract.get('schema') != SCHEMA or contract.get('scoring_profile') != PROFILE:
        raise ValueError('Expected versioned F-binary/E-V-quality3 contract')
    if contract.get('aggregation') != POLICY or 'mix_weights' in contract:
        raise ValueError('Expected the functional-times-quality aggregation')
    if any(k in contract for k in ('conditions','diagnostics','acceptance_units','quality')):
        raise ValueError('Parallel condition layers are not allowed')
    if contract.get('quality_scale_policy') != SCALE_POLICY:
        raise ValueError('Expected the frozen global 0-3 scale')
    rs=contract['rubrics'];us=contract['functional_units']
    if not rs or not us or len({r['id'] for r in rs}) != len(rs) or len({u['id'] for u in us}) != len(us):
        raise ValueError('Empty or duplicate rubric/unit identities')
    positive=lambda v:type(v) in (int,float) and math.isfinite(v) and v>0
    uids={u['id'] for u in us}
    if not all(positive(u['weight']) for u in us) or not math.isclose(sum(u['weight'] for u in us),100,abs_tol=1e-6):
        raise ValueError('Functional unit weights must be positive and sum to 100')
    for r in rs:
        if r['component'] not in {'functional','engineering','visual'}:
            raise ValueError('Rubric must have one category')
        functional = r['component'] == 'functional'
        if r.get('mode') != ('binary' if functional else 'ordinal'):
            raise ValueError('F is binary; E/V is ordinal')
        if functional:
            anchors = r.get('anchors', {})
            if set(anchors) != {'0','1'} or any(not isinstance(s,str) or not s.strip() for s in anchors.values()):
                raise ValueError('F needs 0/1 anchors')
        elif set(r) - QUALITY_FIELDS:
            raise ValueError('E/V uses the global scale; unexpected item-specific fields')
        elif any(k in r for k in ('anchors','source_binary_anchors','sufficient_for_2',
                                  'grade3_distinction','inspection','boundary_example',
                                  'failure_example','valid_alternative_example')):
            raise ValueError('E/V uses the global scale, without item-specific grade anchors or checklists')
        required = ('id','title','requirement','inspection') if functional else ('id','title','requirement')
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in required):
            raise ValueError('Missing rubric description')
        if any(k in r for k in ('conditions','criterion_ids','owners','quality_checks','outcome_quality','facet','full_credit_policy')):
            raise ValueError('Unsupported rubric fields')
        if r['component']=='functional':
            if r.get('unit_id') not in uids or 'weight' in r:raise ValueError('F has one owning weighted unit')
        elif 'unit_id' in r or not positive(r.get('weight')):
            raise ValueError('E/V has one weighted category owner')
    if any(not any(r.get('unit_id')==uid for r in rs) for uid in uids):raise ValueError('Empty functional unit')
    for comp in ('engineering','visual'):
        weights=[r['weight'] for r in rs if r['component']==comp]
        if not weights or not math.isclose(sum(weights),100,abs_tol=1e-6):raise ValueError('E/V weights must each sum to 100')
    validate_gate(contract)
    validate_plan(contract)
    validate_routes(contract)
    from .admission import validate_admission
    validate_admission(contract)


def target_inventory(contract):
    return {("rubric", r["id"]): r for r in contract["rubrics"]}


def validate_record(contract, record, evidence_root: Path, candidate_id):
    validate_contract(contract)
    if record.get("schema") != SCHEMA or record.get("task_id") != contract["task_id"]:
        raise ValueError("Record schema or task mismatch")
    if record.get("candidate_id") != candidate_id:
        raise ValueError("Candidate identity mismatch")
    key = (record.get("kind"), record.get("target"))
    target = target_inventory(contract).get(key)
    if target is None or "state" in record:
        raise ValueError("Use one rubric score; no separate condition verdict")
    track = contract['evaluation_routes'][record['target']]['track']
    if track == 'agent':
        from .programmatic import protected_records
        from .admission import admission_state
        identity = {k: record[k] for k in ('task_id','candidate_id','evaluator_id','attempt_id')}
        bound = protected_records(contract, evidence_root, identity)
        state = admission_state(contract, {k[1]:v['score'] for k,v in bound.items()})
        if not state['run_agent']:
            raise ValueError('Agent grading requires successful prior delivery admission')
    if record.get('judge_track', 'agent') != track:
        raise ValueError('Rubric belongs to the other evaluation track')
    for field in ("rationale", "evaluator_id", "attempt_id"):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise ValueError("Record requires " + field)
    if "score" not in record:
        raise ValueError("Score must be explicit, including null")
    if any(k in record for k in ('quality_checks','quality_assessment','anchor_level','full_credit_audit')):
        raise ValueError('No parallel checklist or separate full-credit audit')
    score = record["score"]
    permitted = {0, 1} if target['component']=='functional' else {0, 1, 2, 3}
    if score is not None and (type(score) is not int or score not in permitted):
        raise ValueError("Score outside this rubric's permitted values")
    if score is None and not record.get("unknown_reason"):
        raise ValueError("Unknown requires a reason")
    if score == 3:
        explanation=record.get('full_credit_evidence')
        if not isinstance(explanation,str) or not explanation.strip():
            raise ValueError('Quality 3 requires positive item-specific full_credit_evidence')
    entries = record.get("evidence", [])
    if not isinstance(entries, list):
        raise ValueError("Evidence must be a list")
    receipts = [evidence_receipt(evidence_root, e) for e in entries]
    if track == 'programmatic':
        from .programmatic import validate_programmatic_record
        validate_programmatic_record(contract, {**record, 'evidence': receipts}, evidence_root)
    if score is not None and not receipts:
        raise ValueError("Known score requires artifact evidence")
    if score is not None and all(e["kind"] == "candidate_document" for e in receipts):
        if not target.get("documentary_only") or record.get("claim_basis") != "document_delivery_requirement":
            raise ValueError("Candidate claims do not prove functional/quality facts")
    if score is not None and target['component'] == 'engineering':
        if not any(e['kind']=='native_measurement' for e in receipts):
            raise ValueError('Engineering quality requires native evidence')
    if score is not None and target['component'] in {'engineering','visual'}:
        if not any(e['kind']=='image' for e in receipts):
            raise ValueError('Quality requires actually viewed candidate image evidence')
    if 'measurement_claims' in record:
        raise ValueError('Cite native measurements in evidence')
    return {**record, "judge_track": track, "evidence": receipts}


def summarize(contract, records):
    validate_contract(contract)
    targets = target_inventory(contract)
    if set(records) - set(targets):
        raise ValueError("Unplanned records")
    values = {}
    for key, target in targets.items():
        row = records.get(key, {})
        score = row.get("score")
        allowed = {0, 1} if target['component']=='functional' else {0, 1, 2, 3}
        if "state" in row or score is not None and (type(score) is not int or score not in allowed):
            raise ValueError("Invalid rubric score")
        values[target["id"]] = score
    unit_results, lower, upper = [], 0., 0.
    for unit in contract["functional_units"]:
        ids = [r["id"] for r in contract["rubrics"] if r.get("unit_id") == unit["id"]]
        scores = [values[rid] for rid in ids]
        state = "fail" if 0 in scores else "pass" if all(s == 1 for s in scores) else "unknown"
        lower += unit["weight"] if state == "pass" else 0
        upper += unit["weight"] if state != "fail" else 0
        unit_results.append({**unit, "state": state, "rubric_ids": ids,
                             "failed_rubrics": [rid for rid in ids if values[rid] == 0]})
    components = {"functional": {
        "score_100": lower if all(u["state"] != "unknown" for u in unit_results) else None,
        "lower_bound": lower, "upper_bound": upper, "units": unit_results,
    }}
    for component in ("engineering", "visual"):
        rubrics = [r for r in contract["rubrics"] if r["component"] == component]
        low = sum(r["weight"] * (values[r["id"]] or 0) / 3 for r in rubrics)
        high = low + sum(r["weight"] for r in rubrics if values[r["id"]] is None)
        known = sum(values[r["id"]] is not None for r in rubrics)
        components[component] = {"score_100": low if known == len(rubrics) else None,
            "lower_bound": low, "upper_bound": high, "known": known, "planned": len(rubrics)}
    # Both supported aggregations are monotone over the component intervals.
    order = contract.get("mix_weights", components)
    low = aggregate_components(contract, {c: components[c]["lower_bound"] for c in order})
    high = aggregate_components(contract, {c: components[c]["upper_bound"] for c in order})
    score = low if all(row["score_100"] is not None for row in components.values()) else None
    missing = [{"kind": k[0], "target": k[1]} for k in targets if k not in records]
    known = sum(s is not None for s in values.values())
    result = apply_gate(contract, {"schema": SCHEMA, "task_id": contract["task_id"],
        "status": "complete" if known == len(values) and score is not None else "partial",
        "score_100": score, "lower_bound": low, "upper_bound": high,
        "components": components, "rubric_scores": values,
        "rubrics_known": known, "rubrics_planned": len(values),
        "records_received": len(records), "records_planned": len(targets), "missing_records": missing,
        "qualification": contract.get("qualification", {}),
        **aggregation_metadata(contract),
        "bound_interpretation": "Unknown remains an interval, never an imputed zero or assumed pass."})

    result['dual_track'] = track_summary(contract, records)
    from .admission import apply_admission
    return apply_admission(contract, result)
