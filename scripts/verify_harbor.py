"""Validate exported task configuration with the official installed Harbor schema."""
import argparse
from pathlib import Path
from harbor.models.task.config import TaskConfig
p=argparse.ArgumentParser();p.add_argument('export',type=Path);a=p.parse_args()
files=sorted(a.export.glob('*/task.toml'))
if not files:raise SystemExit('No task.toml files found')
for path in files:
    TaskConfig.model_validate_toml(path.read_text())
    for relative in ('instruction.md','environment/Dockerfile','tests/test.sh'):
        if not (path.parent/relative).is_file():raise ValueError('Missing '+relative)
print(f'Harbor task schema validated: {len(files)}')
