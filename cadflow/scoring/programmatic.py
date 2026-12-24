"""Run, bind and replay fixed F checks; no model calls or score imputation."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .evidence import safe_child
from .io import write_json
from .routes import canonical_hash, validate_routes

REPORT = 'evidence/programmatic/report.json'
SCHEMA = 'cad.programmatic_acceptance.v1'


def runtime_hash():
    root = Path(__file__).parent
    return canonical_hash({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in sorted(root.glob('*.py'))})


def inventory(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Candidate must be a real directory')
    result = {}
    for p in sorted(root.rglob('*')):
        if p.is_symlink():
            raise ValueError('Candidate contains a symlink')
        if p.is_file():
            result[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result


def _freecad_preflight(path):
    if not path.is_file():
        return {'opened': False, 'reader_error': 'RequiredNativeFileMissing'}
    try:
        with zipfile.ZipFile(path) as archive:
            document = archive.getinfo('Document.xml')
            if document.file_size > 64 * 1024 * 1024:
                return {'opened': None, 'reason': 'Native XML exceeds inspection resource limit'}
            root = ET.fromstring(archive.read(document))
            if root.tag != 'Document':
                return {'opened': False, 'reader_error': 'InvalidNativeDocumentRoot'}
    except (zipfile.BadZipFile, KeyError, ET.ParseError, EOFError):
        return {'opened': False, 'reader_error': 'MalformedNativeArchive'}
    return None


def _freecad(copy, rpc, routes=None):
    path = copy / 'model.FCStd'
    problem = _freecad_preflight(path)
    if problem is not None:
        return problem
    if rpc is None:
        return {'opened': None, 'reason': 'FreeCAD inspection runtime unavailable'}
    source = Path(__file__).with_name('native_checks.py').read_text()
    source += '\n' + Path(__file__).with_name('geometry_checks.py').read_text()
    configurations = {rid: r for rid, r in (routes or {}).items() if r.get('checker','').endswith(('.v2','.v3'))}
    def probe(expression):
        code = source + '\nimport json\n_result = ' + expression + '\nprint("CAD_PROGRAMMATIC=" + json.dumps(_result))\n'
        reply = rpc.execute_code(code)
        if not isinstance(reply, dict) or reply.get('success') is not True:
            raise ValueError('FreeCAD probe execution failed')
        lines = [s.strip().removeprefix('Output: ') for s in reply.get('message', '').splitlines()]
        payloads = [s.split('=', 1)[1] for s in lines if s.startswith('CAD_PROGRAMMATIC=')]
        if len(payloads) != 1:
            raise ValueError('FreeCAD probe returned ambiguous evidence')
        result = json.loads(payloads[0])
        if not isinstance(result, dict):
            raise ValueError('Invalid native result')
        return result

    try:
        result = probe(f'inspect_freecad({str(path)!r})')
        if result.get('opened') not in (True, False, None):
            raise ValueError('Invalid native open result')
    except Exception as exc:
        return {'opened': None, 'reason': 'Native inspection unavailable: ' + type(exc).__name__}
    if result.get('opened') is not True:
        return result
    # Eligibility runs before any task-specific geometry. Preserve each completed
    # fact if another inspection fails; no global scene meshing or semantic BOM.
    if result.get('nonempty') is not True:
        return result
    result['checks'] = {}
    for rid, configuration in configurations.items():
        started = time.monotonic()
        try:
            result['checks'].update(probe(f'inspect_geometry({str(path)!r}, { {rid:configuration}!r})'))
        except Exception as exc:
            result['checks'][rid] = dict(passed=None, reason='Fixed check unavailable: '+type(exc).__name__)
        result['checks'][rid]['elapsed_sec'] = time.monotonic()-started
    return result


def _kicad(copy, cli, project=None):
    from .native_project import select
    project = select(copy) if project is None else project
    if 'pcb' not in project:
        # The caller attaches project_selection to the observation.
        return project.copy()
    pcb, sch = copy / project['pcb'], copy / project['schematic']
    try:
        version = subprocess.run([cli, '--version'], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'opened': None, 'reason': 'KiCad runtime unavailable: ' + type(exc).__name__}
    if version.returncode != 0:
        return {'opened': None, 'reason': 'KiCad version check failed'}
    commands = []
    for args, output in [(['sch', 'export', 'netlist', '--format', 'kicadxml'], copy / '_probe.xml'),
                         (['pcb', 'export', 'svg', '--layers', 'Edge.Cuts'], copy / '_probe.svg')]:
        source = sch if args[0] == 'sch' else pcb
        try:
            r = subprocess.run([cli, *args, '-o', str(output), str(source)], cwd=copy,
                               capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {'opened': None, 'reason': 'KiCad read unavailable: ' + type(exc).__name__}
        commands.append({'operation': args[:3], 'returncode': r.returncode,
                         'output_created': output.exists(), 'stderr': r.stderr[-2000:]})
        if r.returncode == 3 and r.stderr.strip() in ('Failed to load schematic', 'Failed to load board'):
            return {'opened': False, 'reader_error': 'NativeReaderRejectedFile',
                    'commands': commands, 'version': version.stdout.strip()}
        if r.returncode != 0 or not output.exists():
            # Export/library/CLI failures are not all proof of a corrupt artifact.
            return {'opened': None, 'reason': 'Native export did not establish successful read',
                    'commands': commands, 'version': version.stdout.strip()}
    return {'opened': True, 'commands': commands, 'version': version.stdout.strip()}


def verdict(route, observation):
    if route['checker'].endswith(('.v2','.v3')):
        value = observation.get('passed')
        return int(value) if type(value) is bool else None
    value = observation.get('nonempty') if route['checker'] == 'freecad_nonempty.v1' else observation.get('opened')
    if route['checker'] == 'freecad_nonempty.v1' and observation.get('opened') is not True:
        value = None  # File delivery and geometry have separate owners.
    return (1 if value else 0) if type(value) is bool else None


def run_checks(contract, work, identity, *, rpc=None, candidate_relative='assets/candidate',
               kicad_cli=None, kicad_python=None, commit=True):
    from .protocol import validate_contract
    validate_contract(contract)
    started = time.monotonic()
    work = Path(work)
    candidate = safe_child(work, candidate_relative)
    destination = safe_child(work, REPORT)
    if destination.exists():
        protected_records(contract, work, identity)
        return json.loads(destination.read_text())
    before = inventory(candidate)
    from .native_project import load_binding
    project_binding = load_binding(work)
    routes = {rid: contract['evaluation_routes'][rid] for rid in contract['acceptance']['program_order']}
    observations = {}
    with tempfile.TemporaryDirectory(prefix='cad-programmatic-') as temp:
        copy = Path(temp) / 'candidate'
        shutil.copytree(candidate, copy)
        if any(r['checker'].startswith('freecad_') for r in routes.values()):
            observations['freecad'] = _freecad(copy, rpc, routes)
        if any(r['checker'].startswith('kicad_') for r in routes.values()):
            from .native_project import select, load_binding
            project = select(copy, load_binding(work))
            observations['kicad'] = _kicad(copy, kicad_cli or os.environ.get('KICAD_CLI', 'kicad-cli'), project)
            observations['kicad']['project_selection'] = project
            from .eda_programmatic import checks
            observations['kicad']['checks'] = checks(copy,
                {rid: r for rid, r in routes.items() if r.get('checker','').endswith(('.v2','.v3'))},
                kicad_cli or os.environ.get('KICAD_CLI', 'kicad-cli'), kicad_python, project=project) if observations['kicad'].get('opened') is True else {}
    if inventory(candidate) != before:
        raise ValueError('Programmatic inspection changed the original candidate')
    results = {}
    for rid, route in routes.items():
        observation = observations['freecad' if route['checker'].startswith('freecad_') else 'kicad']
        if route['checker'].endswith(('.v2','.v3')):
            observation = observation.get('checks', {}).get(rid, {
                'passed': None, 'reason': observation.get('reason') or
                'Native delivery unavailable; engineering facts were not inspected'})
        else:
            observation = {key: value for key, value in observation.items() if key not in ('checks','quality_measurements')}
        score = verdict(route, observation)
        results[rid] = {'checker': route['checker'], 'score': score, 'observation': observation,
                        'unknown_reason': (observation.get('reason') or
                                           'Native evidence does not establish this fact') if score is None else None}
    report = {'schema': SCHEMA, 'contract_sha256': canonical_hash(contract), 'identity': identity,
              'runtime_sha256': runtime_hash(), 'candidate_relative': candidate_relative,
              'candidate_files': before, 'routes_sha256': canonical_hash(contract['evaluation_routes']),
              'native_project_binding': project_binding, 'results': results, 'original_candidate_unchanged': True, 'elapsed_sec': time.monotonic()-started}
    from .admission import admission_state
    report['admission'] = admission_state(contract, {rid:item['score'] for rid,item in results.items()})
    if destination.exists():
        # An attempt's report is immutable. A retry requires a new attempt/workspace.
        raise FileExistsError('Programmatic report already exists')
    write_json(destination, report)
    rows = protected_records(contract, work, identity)
    if commit:
        from .evidence import commit_record
        for row in rows.values():
            commit_record(contract, row, work, work / 'ledger', identity['candidate_id'],
                          freeze_evidence=True, programmatic=True)
    return report


def protected_records(contract, work, identity):
    validate_routes(contract)
    work = Path(work)
    path = safe_child(work, REPORT)
    if not path.exists():
        return {}
    report = json.loads(path.read_text())
    candidate_relative = 'assets/candidate' if (work / 'assets/candidate').is_dir() else 'candidate'
    if (report.get('schema') != SCHEMA or report.get('identity') != identity
            or report.get('contract_sha256') != canonical_hash(contract)
            or report.get('runtime_sha256') != runtime_hash()
            or report.get('candidate_relative') != candidate_relative
            or report.get('routes_sha256') != canonical_hash(contract['evaluation_routes'])):
        raise ValueError('Programmatic report provenance mismatch')
    from .native_project import load_binding, select
    if report.get('native_project_binding') != load_binding(work):
        raise ValueError('Native project designation changed')
    if report.get('native_project_binding') is not None:
        select(safe_child(work, report['candidate_relative']), report['native_project_binding'])
    if inventory(safe_child(work, report['candidate_relative'])) != report['candidate_files']:
        raise ValueError('Programmatic candidate bytes changed')
    expected = {rid for rid, r in contract['evaluation_routes'].items() if r['track'] == 'programmatic'}
    if set(report['results']) != expected:
        raise ValueError('Programmatic report target inventory changed')
    from .admission import admission_state
    if report.get('admission') != admission_state(contract, {rid:item['score'] for rid,item in report['results'].items()}):
        raise ValueError('Delivery admission differs from measured results')
    rows = {}
    report_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    for rid, item in report['results'].items():
        route = contract['evaluation_routes'][rid]
        score = verdict(route, item['observation'])
        if item['checker'] != route['checker'] or item['score'] != score or type(item['score']) not in (int, type(None)):
            raise ValueError('Programmatic result contradicts measured evidence')
        row = {**identity, 'schema': contract['schema'], 'kind': 'rubric', 'target': rid,
               'judge_track': 'programmatic', 'score': score,
               'rationale': route['checker'] + ': ' + json.dumps(item['observation'], ensure_ascii=False),
               'programmatic_report_sha256': report_hash,
               'evidence': [{'kind': 'native_measurement', 'path': REPORT, 'sha256': report_hash,
                             'observation': 'Fixed native check for ' + rid}]}
        if score is None:
            row['unknown_reason'] = item['unknown_reason']
        rows['rubric', rid] = row
    return rows


def validate_programmatic_record(contract, record, work):
    identity = {k: record[k] for k in ('task_id', 'candidate_id', 'evaluator_id', 'attempt_id')}
    expected = protected_records(contract, work, identity).get(('rubric', record['target']))
    if expected is None:
        raise ValueError('Programmatic result was not produced by the fixed runner')
    for key in ('score', 'judge_track', 'programmatic_report_sha256', 'unknown_reason'):
        if record.get(key) != expected.get(key):
            raise ValueError('Cannot override a programmatic rubric result')
    if not any(e.get('sha256') == expected['programmatic_report_sha256'] for e in record.get('evidence', [])):
        raise ValueError('Programmatic record must cite its bound report')
