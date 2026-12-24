from types import SimpleNamespace
from cadflow import mcp

def test_initialize_and_tools():
    init=mcp.dispatch({'id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26'}})
    assert init['result']['protocolVersion']=='2025-03-26'
    assert mcp.dispatch({'method':'notifications/initialized'}) is None
    tool=mcp.dispatch({'id':2,'method':'tools/list'})['result']['tools'][0]
    assert tool['name']=='execute_code'

def test_native_failure_is_tool_error(monkeypatch):
    monkeypatch.setattr(mcp,'execute',lambda code:SimpleNamespace(returncode=1,stdout='',stderr='native error'))
    r=mcp.dispatch({'id':1,'method':'tools/call','params':{'name':'execute_code','arguments':{'code':'print(1)'}}})
    assert r['result']['isError'] is True

def test_png_delivered_as_image_content(tmp_path,monkeypatch):
    monkeypatch.setattr(mcp,'execute',lambda code:SimpleNamespace(returncode=0,stdout='saved',stderr=''))
    p=tmp_path/'view.png';p.write_bytes(b'\x89PNG\r\n\x1a\n' + b'unit-test-payload')
    r=mcp.dispatch({'id':1,'method':'tools/call','params':{'name':'execute_code','arguments':{'code':'save()','image_path':str(p)}}})
    assert r['result']['isError'] is False
    assert r['result']['content'][1]['type']=='image'

def test_invalid_tool_arguments():
    r=mcp.dispatch({'id':1,'method':'tools/call','params':{'name':'execute_code','arguments':{}}})
    assert r['error']['code']==-32602
