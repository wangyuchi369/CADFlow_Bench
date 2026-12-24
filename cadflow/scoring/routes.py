"""Frozen ownership of each rubric, independent of scores and model identity."""
import hashlib
import json
import math

POLICY = 'cad.task_acceptance.v1'
CHECKERS = {'freecad_native_open.v1', 'freecad_nonempty.v1', 'freecad_geometry.v2', 'freecad_geometry.v3',
            'kicad_native_open.v1', 'kicad_board_geometry.v2', 'kicad_mounting_holes.v2',
            'kicad_parity.v2', 'kicad_connections.v2', 'kicad_erc.v2'}


def validate_config(checker, config):
    def number(value):
        return type(value) in (int, float) and math.isfinite(value)

    if not isinstance(config, dict):
        raise ValueError('Checker configuration must be an object')
    if checker in ('freecad_native_open.v1', 'freecad_nonempty.v1'):
        valid = config == {'native_file': 'model.FCStd'}
    elif checker in ('kicad_native_open.v1', 'kicad_parity.v2', 'kicad_connections.v2', 'kicad_erc.v2'):
        valid = config == {}
    elif checker in ('freecad_geometry.v2', 'freecad_geometry.v3'):
        allowed = {'native_file', 'selector', 'solid_count', 'solid_only', 'valid', 'disjoint',
                   'volume_tolerance', 'bounds', 'length_tolerance'}
        selector = config.get('selector')
        valid = (set(config) <= allowed and config.get('native_file') == 'model.FCStd'
                 and (isinstance(selector, str) and bool(selector) or isinstance(selector, list)
                      and bool(selector) and all(isinstance(s, str) and s for s in selector))
                 and any(k in config for k in ('solid_count', 'solid_only', 'valid', 'disjoint', 'bounds')))
        if 'solid_count' in config:
            valid &= type(config['solid_count']) is int and config['solid_count'] > 0
        for key in ('solid_only', 'valid', 'disjoint'):
            if key in config:
                valid &= type(config[key]) is bool
        if config.get('disjoint'):
            valid &= number(config.get('volume_tolerance')) and config['volume_tolerance'] >= 0
        if 'bounds' in config:
            valid &= (isinstance(config['bounds'], dict) and bool(config['bounds'])
                      and set(config['bounds']) <= {'XMin', 'YMin', 'ZMin', 'XMax', 'YMax', 'ZMax', 'XLength', 'YLength', 'ZLength'}
                      and all(number(v) for v in config['bounds'].values())
                      and number(config.get('length_tolerance')) and config['length_tolerance'] > 0)
    elif checker == 'kicad_board_geometry.v2':
        valid = (set(config) == {'width', 'height', 'thickness', 'copper_layers'}
                 and all(number(v) and v > 0 for v in config.values())
                 and type(config['copper_layers']) is int)
    elif checker == 'kicad_mounting_holes.v2':
        valid = (set(config) == {'centers', 'diameter'} and number(config['diameter']) and config['diameter'] > 0
                 and isinstance(config['centers'], list) and bool(config['centers'])
                 and all(isinstance(p, list) and len(p) == 2 and all(number(v) for v in p) for p in config['centers']))
    else:
        valid = False
    if not valid:
        raise ValueError('Unsupported fixed checker configuration: ' + checker)


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def validate_routes(contract):
    routes = contract.get('evaluation_routes')
    targets = {r['id']: r for r in contract['rubrics']}
    if contract.get('dual_track', {}).get('policy') != POLICY:
        raise ValueError('Expected the frozen dual-track policy')
    if not isinstance(routes, dict) or set(routes) != set(targets):
        raise ValueError('Every rubric needs exactly one evaluation route')
    for rid, route in routes.items():
        if route == {'track': 'agent'}:
            continue
        if (not isinstance(route, dict) or route.get('track') != 'programmatic' 
                or targets[rid]['component'] != 'functional'
                or set(route) != {'track', 'checker', 'config'}
                or route['checker'] not in CHECKERS):
            raise ValueError('Only F can use a registered programmatic checker')
        validate_config(route['checker'], route['config'])
    for split in contract['dual_track'].get('splits', []):
        parent, child = split['agent_rubric'], split['programmatic_rubric']
        if parent not in targets or child not in targets:
            raise ValueError('Split refers to an unknown rubric')
        a, p = targets[parent], targets[child]
        if (routes[parent]['track'] != 'agent' or routes[child]['track'] not in ('programmatic', 'agent')
                or a['component'] != 'functional' or a['unit_id'] != p['unit_id']):
            raise ValueError('Conjunctive split must retain its unit and critical ownership')


def assigned_agent_ids(contract, targets=None):
    validate_routes(contract)
    allowed = set(targets) if targets is not None else set(contract['evaluation_routes'])
    return [r['id'] for r in contract['rubrics']
            if r['id'] in allowed and contract['evaluation_routes'][r['id']]['track'] == 'agent']


def track_summary(contract, records):
    result = {'policy': POLICY}
    for component in ('functional', 'engineering', 'visual'):
        result[component] = {}
        for track in ('programmatic', 'assisted', 'agent'):
            def assignment(rid):
                route = contract['evaluation_routes'][rid]
                return 'assisted' if 'measurement' in route else route['track']
            ids = [r['id'] for r in contract['rubrics'] if r['component'] == component and assignment(r['id']) == track]
            values = [records.get(('rubric', rid), {}).get('score') for rid in ids]
            known = sum(v is not None for v in values)
            row = dict(planned=len(ids), records_received=sum(('rubric', rid) in records for rid in ids),
                       known=known, unknown=len(ids)-known, coverage=known/len(ids) if ids else None,
                       rubric_ids=ids, score_histogram={str(v):values.count(v) for v in range(2 if component=='functional' else 4)})
            if component == 'functional':row.update(passed=values.count(1),failed=values.count(0))
            if track == 'assisted':
                row['bound_measurement_records'] = sum(records.get(('rubric', rid), {}).get('score') is not None and bool(records.get(('rubric', rid), {}).get('measurement_claims')) for rid in ids)
            result[component][track] = row
    return result
