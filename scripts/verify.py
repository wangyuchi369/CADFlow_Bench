"""Verify the companion release; no external services are used."""
import argparse
import json
from pathlib import Path
from cadflow.dataset import verify
p=argparse.ArgumentParser();p.add_argument('dataset',nargs='?',type=Path,default=Path(__file__).resolve().parents[2]/'CADFlow-Dataset');a=p.parse_args()
print(json.dumps(verify(a.dataset),indent=2))
