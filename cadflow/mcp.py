"""Public stdio MCP adapter for native FreeCAD code and PNG inspection."""
import base64
import json
from pathlib import Path
import sys
from .native import execute

TOOL={
    'name':'execute_code',
    'description':'Run Python in native FreeCAD and FreeCADGui. Each call opens a fresh process: explicitly reopen the saved project and save changes before returning. Optionally return an actual saved PNG to the model.',
    'inputSchema':{'type':'object','properties':{
        'code':{'type':'string','description':'Python code executed in FreeCAD; use explicit paths.'},
        'image_path':{'type':'string','description':'Optional path to a PNG saved by the code, returned as an MCP image.'}},
        'required':['code'],'additionalProperties':False}}

def dispatch(message):
    if 'id' not in message:return None
    ident=message['id'];method=message.get('method');params=message.get('params',{})
    def ok(value):return {'jsonrpc':'2.0','id':ident,'result':value}
    def error(code,text):return {'jsonrpc':'2.0','id':ident,'error':{'code':code,'message':text}}
    if method=='initialize':
        versions={'2024-11-05','2025-03-26','2025-06-18'}
        version=params.get('protocolVersion')
        return ok({'protocolVersion':version if version in versions else '2024-11-05',
                   'capabilities':{'tools':{}},'serverInfo':{'name':'cadflow-freecad','version':'1.0.0'}})
    if method=='ping':return ok({})
    if method=='tools/list':return ok({'tools':[TOOL]})
    if method=='tools/call':
        args=params.get('arguments',{})
        if params.get('name')!='execute_code':return error(-32602,'Unknown tool')
        if not isinstance(args,dict) or set(args)-{'code','image_path'} or not isinstance(args.get('code'),str):
            return error(-32602,'Expected code and an optional image_path')
        try:
            r=execute(args['code'])
            content=[{'type':'text','text':r.stdout+('\n'+r.stderr if r.stderr else '')}]
            if r.returncode==0 and args.get('image_path'):
                image=Path(args['image_path']).read_bytes()
                if not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image)>20*1024*1024:
                    raise ValueError('Image must be PNG and no larger than 20 MiB')
                content.append({'type':'image','mimeType':'image/png','data':base64.b64encode(image).decode()})
            return ok({'content':content,'isError':r.returncode!=0})
        except Exception as exc:
            return ok({'content':[{'type':'text','text':type(exc).__name__+': '+str(exc)}],'isError':True})
    return error(-32601,'Method not found')

def main():
    for line in sys.stdin:
        try:
            message=json.loads(line)
            if not isinstance(message,dict):raise ValueError('Object required')
            response=dispatch(message)
        except (ValueError,TypeError):
            response={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Invalid JSON-RPC message'}}
        if response is not None:
            print(json.dumps(response,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
