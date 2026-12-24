"""F critical 0 and E/V critical 0–1 cap only their own category at 60."""
from .profiles import PROFILE
COMPONENTS=('functional','engineering','visual')
PROFILES={PROFILE}
POLICY={'schema':'cad.quality3_acceptance_category_critical_gate.v1','failure_cap':60,'success_cap':100,
        'failure_grades':{'functional':[0],'engineering':[0,1],'visual':[0,1]},
        'aggregation':'minimum_cap_per_component_before_functional_times_quality'}


def validate_gate(contract):
    if contract.get('critical_gate')!=POLICY:raise ValueError('Invalid quality3 gate policy')
    groups=contract.get('critical_rubric_ids_by_component')
    if not isinstance(groups,dict) or set(groups)!=set(COMPONENTS):raise ValueError('Declare F/E/V critical lists')
    if any(type(r.get('critical')) is not bool for r in contract['rubrics']):raise ValueError('Critical must be boolean')
    for comp in COMPONENTS:
        expected=sorted(r['id'] for r in contract['rubrics'] if r['component']==comp and r['critical'])
        if groups[comp]!=expected:raise ValueError('Critical membership differs from owner/flag')
    if contract.get('critical_rubric_ids')!=sorted(rid for ids in groups.values() for rid in ids):
        raise ValueError('Flattened critical list differs')


def gate_state(contract,values):
    validate_gate(contract);groups={};all_rows=[]
    for comp in COMPONENTS:
        rows=[]
        for rid in contract['critical_rubric_ids_by_component'][comp]:
            value=values[rid]
            allowed={0,1} if comp=='functional' else {0,1,2,3}
            if value is not None and (type(value) is not int or value not in allowed):raise ValueError('Invalid critical grade')
            failed=value in POLICY['failure_grades'][comp]
            lo=60 if value is None or failed else 100
            hi=60 if failed else 100
            rows.append(dict(target=rid,component=comp,score=value,cap_lower_bound=lo,cap_upper_bound=hi))
        lo=min([100]+[r['cap_lower_bound'] for r in rows]);hi=min([100]+[r['cap_upper_bound'] for r in rows])
        groups[comp]=dict(cap_100=lo if lo==hi else None,cap_lower_bound=lo,cap_upper_bound=hi,
            critical_rubrics=len(rows),unknown_targets=[r['target'] for r in rows if r['score'] is None],
            triggered=[r for r in rows if r['score'] is not None and r['cap_upper_bound']==60])
        all_rows.extend(rows)
    return dict(policy=POLICY['schema'],scope='component',components=groups,critical_rubrics=len(all_rows),
        unknown_targets=[r['target'] for r in all_rows if r['score'] is None],
        triggered=[r for r in all_rows if r['score'] is not None and r['cap_upper_bound']==60])


def gate_components(components, gate):
    result = {}
    for component in COMPONENTS:
        raw, cap = components[component], gate['components'][component]
        result[component] = dict(
            score_100=min(raw['score_100'], cap['cap_100'])
                if raw['score_100'] is not None and cap['cap_100'] is not None else None,
            raw_score_100=raw['score_100'], cap_100=cap['cap_100'])
        if 'lower_bound' in raw:
            result[component].update(
                lower_bound=min(raw['lower_bound'], cap['cap_lower_bound']),
                upper_bound=min(raw['upper_bound'], cap['cap_upper_bound']))
    return result


def apply_gate(contract, summary):
    from .profiles import aggregate_components
    gate = gate_state(contract, summary['rubric_scores'])
    gated = gate_components(summary['components'], gate)
    result = dict(summary, critical_gate=gate, gated_components=gated,
                  ungated={k: summary[k] for k in ('score_100', 'lower_bound', 'upper_bound')})
    for key in ('lower_bound', 'upper_bound'):
        result[key] = aggregate_components(contract, {c: r[key] for c, r in gated.items()})
    result['score_100'] = (aggregate_components(contract, {c: r['score_100'] for c, r in gated.items()})
        if all(r['score_100'] is not None for r in gated.values()) else None)
    # Determinate bounds do not turn an unassessed rubric into a completed one.
    result['status'] = ('complete' if summary['rubrics_known'] == summary['rubrics_planned']
                        and result['score_100'] is not None else 'partial')
    return result


