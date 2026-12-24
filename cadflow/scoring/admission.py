"""Delivery eligibility is distinct from task quality and infrastructure health."""

POLICY='cad.delivery_admission.v1'


def validate_admission(contract):
    a=contract.get('acceptance',{})
    if a.get('policy')!=POLICY or a.get('rejected_score')!=0:
        raise ValueError('Expected frozen delivery admission policy')
    ids=a.get('delivery_gate_ids')
    if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids):
        raise ValueError('Every task needs explicit delivery gates')
    rubrics={r['id']:r for r in contract['rubrics']}
    allowed={'freecad_native_open.v1','freecad_nonempty.v1','kicad_native_open.v1'}
    for rid in ids:
        r=rubrics.get(rid,{})
        route=contract['evaluation_routes'].get(rid,{})
        if (r.get('component')!='functional' or r.get('critical') is not True or
                route.get('track')!='programmatic' or route.get('checker') not in allowed):
            raise ValueError('Delivery gate must be a critical objective eligibility rubric')
    specs=a.get('specifications',{})
    order=a.get('program_order')
    expected={k for k,v in contract['evaluation_routes'].items() if v['track']=='programmatic'}
    if not isinstance(order,list) or len(order)!=len(set(order)) or set(order)!=expected or order[:len(ids)]!=ids:
        raise ValueError('Program order must cover each checker once, with admission first')
    if set(specs)!=expected:
        raise ValueError('Every program rubric needs a source-bound task specification')
    for rid,spec in specs.items():
        if spec.get('failure_effect')!=('delivery_rejected' if rid in ids else 'functional_category_cap_60'):
            raise ValueError('Acceptance effect differs from its rubric owner')
        if rubrics[rid]['critical'] is not True or not spec.get('sources'):
            raise ValueError('Acceptance facts must be critical and publicly grounded')
        for ref in spec['sources']:
            if (set(ref)!={'path','sha256','quote'} or not ref['quote'] or len(ref['sha256'])!=64
                    or ref['path'].startswith('/') or '..' in ref['path'].split('/')):
                raise ValueError('Invalid public requirement binding')


def admission_state(contract, values):
    validate_admission(contract)
    ids=contract['acceptance']['delivery_gate_ids']
    failed=[rid for rid in ids if values.get(rid)==0]
    unknown=[rid for rid in ids if values.get(rid) is None]
    status='rejected' if failed else 'evaluation_error' if unknown else 'accepted'
    return dict(policy=POLICY,status=status,failed=failed,unknown=unknown,
                run_agent=status=='accepted',score_100=0 if failed else None,
                reason='confirmed_delivery_failure' if failed else 'eligibility_not_established' if unknown else 'eligible_for_task_review')


def apply_admission(contract, summary):
    a=admission_state(contract,summary['rubric_scores'])
    summary={**summary,'admission':a}
    if a['status']=='rejected':
        # Quality rubrics remain unassessed. The zero is the declared delivery
        # veto, never invented E/V grades or an average over missing reviews.
        summary.update(score_100=0.,lower_bound=0.,upper_bound=0.,status='delivery_rejected')
    elif a['status']=='evaluation_error':
        summary.update(score_100=None,status='evaluation_error')
    return summary
