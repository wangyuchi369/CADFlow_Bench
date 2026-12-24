"""CADFlow command line interface."""
import argparse
import json
from pathlib import Path
from . import dataset as ds
from . import evaluate as ev

def main():
    p=argparse.ArgumentParser(prog='cadflow');sub=p.add_subparsers(dest='command',required=True)
    for name in ('verify','list'):
        q=sub.add_parser(name);q.add_argument('dataset',type=Path)
    q=sub.add_parser('prepare');q.add_argument('--dataset',type=Path,required=True);q.add_argument('--task-id',required=True);q.add_argument('--output',type=Path,required=True)
    q=sub.add_parser('init-review');q.add_argument('--dataset',type=Path,required=True);q.add_argument('--task-id',required=True);q.add_argument('--candidate',type=Path,required=True);q.add_argument('--output',type=Path,required=True);q.add_argument('--evaluator',default='independent-judge');q.add_argument('--attempt',default='1')
    q=sub.add_parser('accept');q.add_argument('--work',type=Path,required=True);q.add_argument('--rpc-url');q.add_argument('--freecad-process',action='store_true');q.add_argument('--kicad-cli',default='kicad-cli')
    q=sub.add_parser('record');q.add_argument('--work',type=Path,required=True);q.add_argument('--record',type=Path,required=True)
    q=sub.add_parser('score');q.add_argument('--work',type=Path,required=True)
    q=sub.add_parser('aggregate');q.add_argument('--dataset',type=Path,required=True);q.add_argument('--results',nargs='+',type=Path,required=True);q.add_argument('--output',type=Path,required=True)
    q=sub.add_parser('export-harbor');q.add_argument('--dataset',type=Path,required=True);q.add_argument('--task-id',action='append');q.add_argument('--output',type=Path,required=True);q.add_argument('--stage',choices=['generate','judge'],default='generate');q.add_argument('--candidate',type=Path);q.add_argument('--image',default='cadflow-tools:1.0');q.add_argument('--agent-timeout',type=int,default=43200)
    a=p.parse_args()
    try:
        if a.command=='verify':r=ds.verify(a.dataset)
        elif a.command=='list':r=ds.manifest(a.dataset)['tasks']
        elif a.command=='prepare':r=ds.prepare(a.dataset,a.task_id,a.output)
        elif a.command=='init-review':r=ev.init_review(a.dataset,a.task_id,a.candidate,a.output,a.evaluator,a.attempt)
        elif a.command=='accept':
            rpc=None
            if a.rpc_url:
                import xmlrpc.client
                rpc=xmlrpc.client.ServerProxy(a.rpc_url,allow_none=True)
            elif a.freecad_process:
                from .native import FreeCADProcess
                rpc=FreeCADProcess()
            report=ev.accept(a.work,rpc,a.kicad_cli);r={'admission':report['admission'],'results':{k:v['score'] for k,v in report['results'].items()}}
        elif a.command=='record':r={'event':str(ev.record(a.work,ds.read(a.record)))}
        elif a.command=='score':
            result=ev.score(a.work);r={'task_id':result['identity']['task_id'],'score_100':result['score_100'],'status':result['status'],'result':str(a.work/'result.json')}
        elif a.command=='aggregate':
            r=ev.aggregate(a.results,[t['task_id'] for t in ds.manifest(a.dataset)['tasks']]);ds.write(a.output,r)
        elif a.command=='export-harbor':
            from .harbor import export
            r=export(a.dataset,a.output,a.task_id,a.stage,a.candidate,a.image,a.agent_timeout)
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,OSError,KeyError) as exc:
        p.exit(2,f'cadflow: {exc}\n')
