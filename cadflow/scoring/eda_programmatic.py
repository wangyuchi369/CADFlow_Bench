"""Fixed native PCB facts and unsuppressed electrical checks on disposable copies."""
import json
import os
from pathlib import Path
import subprocess
import sys


def unknown(reason):
    return {'passed': None, 'reason': reason}


def command(args, cwd):
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=180)
        return {'returncode': p.returncode, 'stderr': p.stderr[-2000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'returncode': None, 'error': type(exc).__name__}


def board_verdict(config, measurements, holes=False):
    if holes:
        observed = measurements['holes']
        # One physical aperture per requested location. Segmented board contours
        # that pcbnew cannot bind as circular holes are unresolved, not rejected.
        matches = []
        for x, y in config['centers']:
            matches.append([i for i, h in enumerate(observed)
                            if abs(h['x'] - x) <= 1e-6 and abs(h['y'] - y) <= 1e-6
                            and abs(h['dx'] - config['diameter']) <= 1e-6
                            and abs(h['dy'] - config['diameter']) <= 1e-6])
        if all(len(m) == 1 for m in matches) and len({m[0] for m in matches}) == len(matches):
            return dict(passed=True, holes=observed)
        # A definite wrong diameter at the fixed point is a failure; absence may
        # be an alternatively constructed Edge.Cuts aperture, so remains unknown.
        wrong = [h for h in observed if any(abs(h['x']-x) <= 1e-6 and abs(h['y']-y) <= 1e-6
                                          for x, y in config['centers'])
                 and (abs(h['dx']-config['diameter']) > 1e-6 or abs(h['dy']-config['diameter']) > 1e-6)]
        missing = [(x,y) for (x,y), m in zip(config['centers'],matches) if not m
                   and not any(x0 <= x <= x1 and y0 <= y <= y1 for x0,y0,x1,y1 in measurements.get('cutouts',[]))]
        return dict(passed=False if wrong or missing else None, holes=observed,
                    reason='Wrong drill at a prescribed mounting position' if wrong else
                    'Missing drilled aperture at a prescribed mounting position' if missing else
                    'Required circular apertures not all identifiable; contour inspection required')
    return dict(passed=all(abs(measurements[k] - config[k]) <= 1e-6
                           for k in ('width', 'height', 'thickness', 'copper_layers')),
                measurements={k: measurements[k] for k in ('width', 'height', 'thickness', 'copper_layers')})


def checks(copy, routes, cli, python=None, *, project=None):
    result = {rid: unknown('Native project unavailable') for rid in routes}
    from .native_project import select
    project = select(copy) if project is None else project
    if 'pcb' not in project:
        return {rid: unknown(project.get('reason', 'Native project unavailable')) for rid in routes}
    board, sch = copy / project['pcb'], copy / project['schematic']
    pro = board.with_suffix('.kicad_pro')
    native = copy / '_board_measurements.json'
    invocation = command([python or os.environ.get('KICAD_PYTHON', sys.executable),
                          str(Path(__file__).with_name('eda_checks.py')), str(board), str(native)], copy)
    measurements = json.loads(native.read_text()) if invocation['returncode'] == 0 and native.exists() else None
    for rid, route in routes.items():
        if route['checker'] in ('kicad_board_geometry.v2', 'kicad_mounting_holes.v2'):
            result[rid] = (board_verdict(route['config'], measurements,
                                        route['checker'] == 'kicad_mounting_holes.v2') if measurements
                           else unknown('pcbnew native measurements unavailable'))
            result[rid]['native_command'] = invocation
    if not any(r['checker'] in ('kicad_parity.v2', 'kicad_connections.v2', 'kicad_erc.v2') for r in routes.values()):
        return result
    if not pro.exists():
        return result
    try:
        data = json.loads(pro.read_text())
        ds = data.setdefault('board', {}).setdefault('design_settings', {})
        ds['drc_exclusions'] = []
        ds.pop('rule_severities', None)
        ec = data.setdefault('erc', {})
        ec['erc_exclusions'] = []
        ec.pop('rule_severities', None)
        pro.write_text(json.dumps(data))
        # Prevent user-authored rule conditions from suppressing shorts. No
        # manufacturing requirements are scored here; those stay with their F.
        board.with_suffix('.kicad_dru').write_text('(version 1)\n')
    except (ValueError, OSError):
        return result
    for operation, suffix, extra in [('pcb', 'drc', ['--schematic-parity', '--all-track-errors']),
                                      ('sch', 'erc', [])]:
        output = copy / ('_fixed_' + suffix + '.json')
        cmd = command([cli, operation, suffix, '--format', 'json', '--severity-all',
                       '--exit-code-violations', *extra, '-o', str(output),
                       str(board if operation == 'pcb' else sch)], board.parent)
        if cmd['returncode'] not in (0, 5) or not output.exists():
            continue
        try:
            report = json.loads(output.read_text())
            for rid, route in routes.items():
                checker = route['checker']
                if checker == 'kicad_parity.v2' and suffix == 'drc':
                    if 'schematic_parity' not in report:
                        continue
                    violations = report['schematic_parity']
                elif checker == 'kicad_connections.v2' and suffix == 'drc':
                    if 'unconnected_items' not in report or 'violations' not in report:
                        continue
                    violations = report['unconnected_items'] + [v for v in report['violations']
                                    if v.get('type') in ('shorting_items', 'tracks_crossing')]
                elif checker == 'kicad_erc.v2' and suffix == 'erc':
                    if 'sheets' not in report:
                        continue
                    violations = [v for sheet in report['sheets'] for v in sheet.get('violations', [])
                                  if v.get('severity') == 'error']
                else:
                    continue
                result[rid] = dict(passed=not violations, violations=violations, command=cmd,
                                   rule_exclusions_cleared=True, checker_report=report)
        except (ValueError, KeyError, TypeError):
            continue
    return result
