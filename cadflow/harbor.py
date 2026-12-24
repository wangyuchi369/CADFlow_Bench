"""Export independent local Harbor generation or judging tasks."""
import json
import re
import shutil
from pathlib import Path
from .dataset import manifest, prepare, write, digest, verify
from .evaluate import init_review

TEMPLATES=Path(__file__).parent/'templates'

def export(dataset, output, task_ids=None, stage='generate', candidate=None, image='cadflow-tools:1.0', agent_timeout=43200):
    dataset,output=Path(dataset),Path(output)
    verify(dataset)
    if output.exists():raise FileExistsError(output)
    if not re.fullmatch(r'[A-Za-z0-9_./:@-]+',image):raise ValueError('Invalid container image name')
    if agent_timeout<=0:raise ValueError('Agent timeout must be positive')
    rows=manifest(dataset)['tasks'];selected=task_ids or [r['task_id'] for r in rows]
    if len(set(selected))!=len(selected) or set(selected)-{r['task_id'] for r in rows}:raise ValueError('Invalid task selection')
    if stage=='judge' and (len(selected)!=1 or candidate is None):raise ValueError('Judge export needs one task and --candidate')
    if stage=='generate' and candidate is not None:raise ValueError('Generation does not consume a candidate')
    output.mkdir(parents=True)
    for tid in selected:
        task=output/tid;environment=task/'environment';tests=task/'tests'
        environment.mkdir(parents=True);tests.mkdir()
        docker = f'FROM {image}\nWORKDIR /workspace\n'
        if stage=='generate':
            prepare(dataset,tid,environment/'inputs')
            docker+='COPY inputs /workspace/inputs\nRUN mkdir -p /workspace/output && ln -s /workspace/inputs/assets /workspace/assets && ln -s /workspace/inputs/task.md /workspace/task.md\n'
            instruction='''Complete the engineering task in /workspace/inputs/task.md. Read
/workspace/inputs/GENERATION_POLICY.md and all supplied attachments. The
/workspace/assets path points to the input assets. Use cadflow-native SCRIPT.py
for FreeCAD Python/GUI operations (including native renders), or kicad-cli and
/usr/bin/python3 with pcbnew for KiCad. Work in /workspace and save all requested
outputs under /workspace/output. Keep the native project editable, save early,
and finish within the allotted time. The exporter records delivery only; quality
is evaluated separately by an independent judge.
'''
            artifact='/workspace/output';test_script='''set -eu
mkdir -p /logs/verifier
python3 - <<'PYTHON'
import json,pathlib,hashlib
p=pathlib.Path('/workspace/output')
files={str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file() and not f.is_symlink()}
pathlib.Path('/logs/verifier/export.json').write_text(json.dumps({'files':files,'quality_evaluated':False},indent=2))
pathlib.Path('/logs/verifier/reward.json').write_text(json.dumps({'exported':int(bool(files))}))
PYTHON
'''
        else:
            shutil.copytree(Path(__file__).parent, environment/'cadflow',
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            docker += 'COPY cadflow /opt/cadflow/cadflow\nENV PYTHONPATH=/opt/cadflow\n'
            docker += """RUN printf '#!/bin/sh\\nexec python3 -m cadflow "$@"\\n' > /usr/local/bin/cadflow && chmod +x /usr/local/bin/cadflow
"""
            init_review(dataset,tid,candidate,environment/'review')
            docker+='COPY review /workspace/review\nRUN cadflow accept --work /workspace/review --freecad-process\n'
            instruction=(TEMPLATES/'judge_instruction.md').read_text();artifact='/workspace/review'
            test_script='''set -eu
mkdir -p /logs/verifier
cadflow score --work /workspace/review
cp /workspace/review/result.json /logs/verifier/result.json
python3 - <<'PYTHON'
import json,pathlib
r=json.loads(pathlib.Path('/logs/verifier/result.json').read_text());v=r['score_100']
metrics={'score_available':int(v is not None)}
if v is not None: metrics['reward']=v/100
pathlib.Path('/logs/verifier/reward.json').write_text(json.dumps(metrics))
PYTHON
'''
        (environment/'Dockerfile').write_text(docker)
        (task/'instruction.md').write_text(instruction)
        (tests/'test.sh').write_text('#!/bin/bash\n'+test_script)
        (task/'task.toml').write_text(f'''version = "1.0"
artifacts = [{json.dumps(artifact)}]
[metadata]
name = "CADFlow-{tid}-{stage}"
task_id = "{tid}"
stage = "{stage}"
[agent]
timeout_sec = {float(agent_timeout)}
[verifier]
timeout_sec = 600.0
[environment]
build_timeout_sec = 3600.0
cpus = 8
memory_mb = 16384
storage_mb = 51200
gpus = 0
''')
        if next(r for r in rows if r['task_id']==tid)['toolchain']=='freecad':
            with (task/'task.toml').open('a') as config:
                config.write('\n[[environment.mcp_servers]]\nname = "freecad"\ntransport = "stdio"\ncommand = "python3"\nargs = ["-m", "cadflow.mcp"]\n')
    write(output/'export_manifest.json',{'schema':'cadflow.harbor.v1','harbor_version':'0.23.0','release':'cadflow-1.0.0','stage':stage,'tasks':selected,'base_image':image})
    (output/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(output).as_posix()}\n' for p in sorted(output.rglob('*')) if p.is_file() and p.name!='SHA256SUMS'))
    return {'output':str(output),'tasks':len(selected),'stage':stage}
