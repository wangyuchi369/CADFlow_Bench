"""Deterministic native-project selection, with optional evidence-bound designation."""
import hashlib
import json
from pathlib import Path
from .evidence import safe_child

BINDING = 'assets/private/native_project.json'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select(root, binding=None):
    root = Path(root)
    boards = sorted(root.rglob('*.kicad_pcb'))
    sheets = sorted(root.rglob('*.kicad_sch'))
    if binding is not None:
        if binding.get('schema') != 'cad.native_project_binding.v1':
            raise ValueError('Unknown native project binding')
        pcb, sch = (safe_child(root, binding[k]) for k in ('pcb', 'schematic'))
        source = safe_child(root, binding['source_path'])
        if (pcb.suffix != '.kicad_pcb' or sch.suffix != '.kicad_sch'
                or not all(p.is_file() for p in (pcb, sch, source))):
            raise ValueError('Invalid designated native project')
        expected = {binding[k]: digest(p) for k,p in [('pcb',pcb),('schematic',sch),('source_path',source)]}
        if expected != binding.get('files_sha256'):
            raise ValueError('Native project binding bytes changed')
        quote = binding.get('source_quote')
        if (not isinstance(quote,str) or len(quote.strip()) < 8
                or quote not in source.read_text(errors='replace')
                or not binding.get('selection_reason')):
            raise ValueError('Native project designation lacks source evidence')
        return dict(pcb=binding['pcb'],schematic=binding['schematic'],method='source_bound_designation',binding=binding)
    if not boards or not sheets:
        return dict(opened=False,reader_error='RequiredNativeFilesMissing',missing_types=[s for s,files in [('.kicad_pcb',boards),('.kicad_sch',sheets)] if not files])
    paired = [p for p in boards if p.with_suffix('.kicad_sch').is_file()]
    rooted = [p for p in paired if p.parent == root]
    if len(rooted) == 1:
        pcb = rooted[0]; sch = pcb.with_suffix('.kicad_sch'); method = 'unique_root_paired_project'
    elif len(boards) == 1:
        pcb = boards[0]; sch = pcb.with_suffix('.kicad_sch'); method = 'unique_native_project'
        if not sch.is_file() and len(sheets)==1:
            sch=sheets[0]
        if not sch.is_file():
            return dict(opened=None,reason='Project file names need explicit binding')
    else:
        return dict(opened=None,reason='Multiple native projects require source-bound designation',projects=[p.relative_to(root).as_posix() for p in boards])
    return dict(pcb=pcb.relative_to(root).as_posix(),schematic=sch.relative_to(root).as_posix(),method=method)


def load_binding(work):
    path=safe_child(Path(work),BINDING)
    return json.loads(path.read_text()) if path.exists() else None
