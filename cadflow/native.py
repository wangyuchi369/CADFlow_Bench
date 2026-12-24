"""Execute an inspection script in a real FreeCAD GUI process under Xvfb."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

def execute(source, timeout=300):
    binary=os.environ.get('FREECAD_BIN') or shutil.which('FreeCAD') or shutil.which('freecad')
    if not binary:
        raise RuntimeError('FreeCAD executable not found; set FREECAD_BIN')
    with tempfile.TemporaryDirectory(prefix='cadflow-native-') as d:
        macro=Path(d)/'run.FCMacro'
        # FreeCAD redirects print() to its GUI report panel, even under Xvfb.
        macro.write_text('import sys, os, traceback\n'
                         'sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__\n'
                         'try:\n    exec(compile('+repr(source)+', "inspection.py", "exec"), globals())\n'
                         'except BaseException:\n    traceback.print_exc()\n    sys.stdout.flush()\n    sys.stderr.flush()\n    os._exit(1)\n'
                         'sys.stdout.flush()\nsys.stderr.flush()\nos._exit(0)\n')
        command=[binary,str(macro)]
        if not os.environ.get('DISPLAY'):
            if not shutil.which('xvfb-run'):
                raise RuntimeError('Install xvfb or provide a DISPLAY')
            command=['xvfb-run','-a',*command]
        return subprocess.run(command,capture_output=True,text=True,timeout=timeout)

class FreeCADProcess:
    def execute_code(self,code):
        result=execute(code)
        return {'success':result.returncode==0,'message':result.stdout,'stderr':result.stderr}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('script',type=Path);p.add_argument('--timeout',type=int,default=300)
    a=p.parse_args();r=execute(a.script.read_text(),a.timeout)
    print(r.stdout,end='');print(r.stderr,end='',file=__import__('sys').stderr)
    raise SystemExit(r.returncode)
