"""Portable dataset access and integrity verification."""
import hashlib
import json
import os
import shutil
from pathlib import Path
from .scoring.evidence import safe_child
from .scoring.protocol import validate_contract

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')

def manifest(root):
    value = read(Path(root)/'manifest.json')
    if value.get('schema') != 'cadflow.dataset.v1':
        raise ValueError('Unsupported dataset schema')
    ids = [r['task_id'] for r in value['tasks']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate task IDs')
    return value

def task(root, task_id):
    rows = [r for r in manifest(root)['tasks'] if r['task_id'] == task_id]
    if len(rows) != 1:
        raise ValueError('Unknown task: '+task_id)
    return rows[0]

def copy_directory(source, destination):
    source, destination = Path(source), Path(destination)
    if source.is_symlink() or not source.is_dir():
        raise ValueError('Source must be a real directory')
    if destination.exists():
        raise FileExistsError(destination)
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError('Destination cannot be inside source')
    if any(p.is_symlink() for p in source.rglob('*')):
        raise ValueError('Symlinks are not allowed')
    shutil.copytree(source, destination)

def _release_files(root):
    # A Git clone and an hf download add bookkeeping outside the release.
    # Only skip those exact root locations. A nested task file is still an input.
    metadata = {Path('.git'), Path('.cache/huggingface')}
    for directory, dirs, files in os.walk(root, onerror=_raise_walk_error):
        parent = Path(directory).relative_to(root)
        for name in dirs.copy():
            child = parent / name
            if child in metadata:
                dirs.remove(name)
            elif (root / child).is_symlink():
                raise ValueError(f'Unexpected symlink: {child}')
        for name in files:
            child = parent / name
            if child not in metadata and child != Path('SHA256SUMS'):
                yield child.as_posix()


def _raise_walk_error(error):
    raise error


def verify(root):
    root = Path(root)
    m = manifest(root)
    sums = root/'SHA256SUMS'
    if not sums.is_file():
        raise ValueError('Dataset SHA256SUMS is missing')
    listed = set()
    for line in sums.read_text().splitlines():
        expected, relative = line.split('  ', 1)
        if relative in listed:
            raise ValueError('Duplicate checksum path')
        listed.add(relative)
        path = safe_child(root, relative)
        if not path.is_file() or digest(path) != expected:
            raise ValueError('File hash mismatch: '+relative)
    actual = set(_release_files(root))
    if actual != listed:
        mismatch = min(actual ^ listed)
        raise ValueError(f'Dataset inventory differs from SHA256SUMS: {mismatch}')
    with (root / 'queries.jsonl').open(encoding='utf-8') as stream:
        queries = [json.loads(line) for line in stream]
    if len(queries) != len(m['tasks']):
        raise ValueError('Query count differs from manifest')
    rubrics = 0
    for row, query in zip(m['tasks'], queries, strict=True):
        public = safe_child(root, row['public_dir'])
        fields = ('task_id', 'title', 'language', 'primary_domain', 'toolchain', 'native_edit', 'assets')
        expected = {key: row[key] for key in fields}
        expected['query'] = safe_child(public, 'task.md').read_text(encoding='utf-8')
        if query != expected:
            raise ValueError('Query differs from public task: ' + row['task_id'])
        c = read(safe_child(root, row['contract']))
        validate_contract(c)
        if c['task_id'] != row['task_id'] or len(c['rubrics']) != row['rubric_count']:
            raise ValueError('Task/contract identity differs')
        rubrics += len(c['rubrics'])
        for a in row['assets']:
            if digest(safe_child(public,a['path'])) != a['sha256']:
                raise ValueError('Asset differs: '+a['path'])
        for spec in c['acceptance']['specifications'].values():
            for ref in spec['sources']:
                path = safe_child(public, ref['path'])
                if digest(path) != ref['sha256'] or ref['quote'] not in path.read_text():
                    raise ValueError('Unbound acceptance source')
        for r in c['rubrics']:
            for ref in r.get('public_source_bindings', []):
                if ref['quote'] not in safe_child(public,ref['path']).read_text():
                    raise ValueError('Unbound rubric source')
    return {'verified':True,'tasks':len(m['tasks']),'rubrics':rubrics,'files':len(listed)}

def prepare(root, task_id, output):
    root, output = Path(root), Path(output)
    row = task(root,task_id)
    copy_directory(safe_child(root,row['public_dir']),output)
    write(output/'input.json',{k:row[k] for k in ('task_id','title','language','toolchain','assets')})
    return {'task_id':task_id,'workspace':str(output),'rubrics_included':False}
