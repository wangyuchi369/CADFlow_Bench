"""Validate the task contract’s mapping of rubrics to inspection stages."""
STAGES=('delivery','native_structure','geometry','preservation','behavior','downstream','engineering_quality','visual_quality')
SCHEMA='cad.verification_stages.v1'


def validate_plan(contract):
    plan=contract.get('verification_plan')
    if plan is None:return
    if plan.get('schema')!=SCHEMA:raise ValueError('Unknown verification plan')
    stages=plan.get('stages',[])
    if len(stages)!=len(STAGES) or {s['id'] for s in stages}!=set(STAGES):
        raise ValueError('Verification plan must declare each stage once')
    targets={r['id']:r for r in contract['rubrics']};seen=set()
    for s in stages:
        ids=s.get('rubric_ids')
        if not isinstance(ids,list) or len(ids)!=len(set(ids)) or not set(ids)<=set(targets) or seen&set(ids):
            raise ValueError('Invalid or duplicate verification rubric mapping')
        if not isinstance(s.get('scope'),str) or not s['scope'].strip():raise ValueError('Stage needs scope or N/A reason')
        if not isinstance(s.get('evidence_method'),str) or ids and not s['evidence_method'].strip():raise ValueError('Mapped stage needs evidence method')
        for rid in ids:
            comp=targets[rid]['component']
            if comp=='functional' and s['id'] not in STAGES[:6] or comp!='functional' and s['id']!=comp+'_quality':
                raise ValueError('Stage does not match rubric category')
        seen.update(ids)
    if seen!=set(targets):raise ValueError('Verification plan must cover every rubric')
