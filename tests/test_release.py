import copy
import json
from pathlib import Path
import zipfile
import pytest
from cadflow import dataset as ds, evaluate as ev
from cadflow.scoring.protocol import summarize, validate_contract
from cadflow.scoring.observed import aggregate_observed
from cadflow.scoring.profiles import aggregate_components
from cadflow.scoring.evidence import safe_child

DATA=Path(__file__).resolve().parents[2]/'CADFlow-Dataset'

@pytest.fixture
def contract():
    if not DATA.is_dir():pytest.skip('Set up the companion CADFlow-Dataset beside the code repository')
    return ds.read(DATA/'evaluation/cf_0001/contract.json')

def good(c,quality=2):
    return {('rubric',r['id']):{'score':1 if r['component']=='functional' else quality} for r in c['rubrics']}

def total(c,records):
    return aggregate_observed(c,summarize(c,records))

def test_all_contracts_and_final_counts():
    if not DATA.is_dir():pytest.skip('Companion dataset required')
    m=ds.manifest(DATA)
    assert len(m['tasks'])==130
    assert m['counts']['rubrics']=={'functional':3867,'engineering':638,'visual':668}
    for row in m['tasks']:
        c=ds.read(DATA/row['contract']);validate_contract(c)
        assert total(c,good(c))['score_100']==pytest.approx(200/3)
        assert total(c,good(c,3))['score_100']==pytest.approx(100)

def test_equal_quality_weighting(contract):
    assert aggregate_components(contract,{'functional':80,'engineering':90,'visual':30})==48

def test_delivery_rejection_keeps_quality_unknown(contract):
    rid=contract['acceptance']['delivery_gate_ids'][0]
    result=summarize(contract,{('rubric',rid):{'score':0}})
    assert result['score_100']==result['lower_bound']==result['upper_bound']==0
    assert result['admission']['status']=='rejected'
    assert result['components']['engineering']['score_100'] is None

def test_unknown_delivery_not_zero(contract):
    r=summarize(contract,{})
    assert r['score_100'] is None
    assert r['admission']['status']=='evaluation_error'

def test_critical_gate_affects_only_owner(contract):
    records=good(contract,3)
    e=next(r for r in contract['rubrics'] if r['component']=='engineering' and r['critical'])
    records['rubric',e['id']]={'score':1}
    r=total(contract,records)
    assert r['gated_components']['engineering']['score_100']==60
    assert r['gated_components']['visual']['score_100']==pytest.approx(100)
    assert r['score_100']==pytest.approx(80)

def test_unknown_critical_cap_blocks_point_score(contract):
    records=good(contract)
    rid=contract['critical_rubric_ids_by_component']['visual'][0]
    records['rubric',rid]={'score':None}
    r=total(contract,records)
    assert r['score_100'] is None
    assert r['lower_bound']<r['upper_bound']

def test_unit_failure_owns_one_weight_even_with_unknown_member(contract):
    c=contract;records=good(c)
    gates=set(c['acceptance']['delivery_gate_ids'])
    unit=next(u for u in c['functional_units'] if len([r for r in c['rubrics'] if r.get('unit_id')==u['id'] and r['id'] not in gates])>=2)
    members=[r for r in c['rubrics'] if r.get('unit_id')==unit['id'] and r['id'] not in gates]
    records['rubric',members[0]['id']]={'score':0};records['rubric',members[1]['id']]={'score':None}
    r=total(c,records)
    assert r['components']['functional']['assessed_weight']==100
    assert r['components']['functional']['score_100']==pytest.approx(100-unit['weight'])

@pytest.mark.parametrize('bad',[True,2,0.5,-1,'1'])
def test_invalid_functional_values_rejected(contract,bad):
    records=good(contract);records['rubric',contract['rubrics'][0]['id']]={'score':bad}
    with pytest.raises(ValueError):summarize(contract,records)

def test_public_prepare_excludes_judge(tmp_path):
    if not DATA.is_dir():pytest.skip('Companion dataset required')
    output=tmp_path/'public';ds.prepare(DATA,'cf_0001',output)
    assert (output/'task.md').read_bytes()==(DATA/'tasks/cf_0001/task.md').read_bytes()
    assert not list(output.rglob('contract.json'))
    assert not list(output.rglob('RUBRICS.md'))
    with pytest.raises(FileExistsError):ds.prepare(DATA,'cf_0001',output)

def test_native_absence_rejection_and_candidate_tamper(tmp_path,contract):
    candidate=tmp_path/'candidate';candidate.mkdir()
    work=tmp_path/'review';ev.init_review(DATA,'cf_0001',candidate,work)
    r=ev.accept(work)
    assert r['admission']['status']=='rejected'
    result=ev.score(work)
    assert result['score_100']==0
    (work/'assets/candidate/new.txt').write_text('changed')
    with pytest.raises(ValueError):ev.score(work)

def test_unavailable_freecad_remains_unknown(tmp_path,contract):
    candidate=tmp_path/'candidate';candidate.mkdir()
    with zipfile.ZipFile(candidate/'model.FCStd','w') as z:z.writestr('Document.xml','<Document/>')
    work=tmp_path/'review';ev.init_review(DATA,'cf_0001',candidate,work)
    assert ev.accept(work)['admission']['status']=='evaluation_error'
    assert ev.score(work)['score_100'] is None

def test_agent_cannot_override_fixed_verdict(tmp_path,contract):
    candidate=tmp_path/'candidate';candidate.mkdir()
    work=tmp_path/'review';ev.init_review(DATA,'cf_0001',candidate,work);ev.accept(work)
    with pytest.raises(ValueError,match='owned'):
        ev.record(work,{'target':contract['acceptance']['delivery_gate_ids'][0],'score':1})

def test_frozen_program_report_tampering_rejected(tmp_path,contract):
    candidate=tmp_path/'candidate';candidate.mkdir();work=tmp_path/'review'
    ev.init_review(DATA,'cf_0001',candidate,work);ev.accept(work)
    p=work/'evidence/programmatic/report.json';r=ds.read(p)
    r['results'][contract['acceptance']['delivery_gate_ids'][0]]['score']=1;ds.write(p,r)
    with pytest.raises(ValueError):ev.score(work)

def test_known_agent_verdict_requires_evidence(tmp_path,contract):
    candidate=tmp_path/'candidate';candidate.mkdir()
    with zipfile.ZipFile(candidate/'model.FCStd','w') as z:z.writestr('Document.xml','<Document/>')
    class NativeStub:
        def execute_code(self,code):
            return {'success':True,'message':'CAD_PROGRAMMATIC={"opened": true, "nonempty": true}'}
    work=tmp_path/'review';ev.init_review(DATA,'cf_0001',candidate,work);ev.accept(work,rpc=NativeStub())
    rid=next(r['id'] for r in contract['rubrics'] if contract['evaluation_routes'][r['id']]['track']=='agent')
    with pytest.raises(ValueError,match='evidence'):
        ev.record(work,{'target':rid,'score':1,'rationale':'Claim without evidence','evidence':[]})
    ev.record(work,{'target':rid,'score':None,'rationale':'Inspection incomplete','unknown_reason':'No bound state observation','evidence':[]})
    assert ev.score(work)['score_100'] is None

def test_path_and_symlink_boundaries(tmp_path):
    for path in ('../outside','/absolute','a/../../outside'):
        with pytest.raises(ValueError):safe_child(tmp_path,path)
    (tmp_path/'link').symlink_to(tmp_path.parent)
    with pytest.raises(ValueError):safe_child(tmp_path,'link/file')

def test_summary_keeps_zero_and_missing_separate(tmp_path):
    files=[]
    for tid,score in [('a',80),('b',0),('c',None)]:
        p=tmp_path/(tid+'.json');ds.write(p,{'schema':'cadflow.result.v1','release':'cadflow-1.0.0','identity':{'task_id':tid},'score_100':score});files.append(p)
    r=ev.aggregate(files,['a','b','c','d'])
    assert (r['planned'],r['positive'],r['zero'],r['missing'])==(4,1,1,2)
    assert r['positive_mean']==80 and r['zero_included_mean']==40
    with pytest.raises(ValueError):ev.aggregate(files+[files[0]],['a','b','c','d'])

def test_harbor_generation_has_no_contract_and_rejects_overwrite(tmp_path):
    if not DATA.is_dir():pytest.skip('Companion dataset required')
    from cadflow.harbor import export
    out=tmp_path/'harbor';export(DATA,out,['cf_0001'])
    generation = out / 'cf_0001/environment'
    assert not list(generation.rglob('contract.json'))
    assert not (generation / 'cadflow').exists()
    candidate = tmp_path / 'candidate'
    candidate.mkdir()
    export(DATA, tmp_path / 'judge', ['cf_0001'], stage='judge', candidate=candidate)
    judge = tmp_path / 'judge/cf_0001/environment'
    assert (judge / 'cadflow/scoring/protocol.py').is_file()
    assert (judge / 'review/assets/private/contract.json').is_file()
    import tomllib
    c=tomllib.loads((out/'cf_0001/task.toml').read_text())
    assert c['environment']['gpus']==0
    assert c['artifacts']==['/workspace/output']
    with pytest.raises(FileExistsError):export(DATA,out,['cf_0001'])


def test_download_metadata_and_unlisted_payload(tmp_path):
    ds.write(tmp_path / "manifest.json", {"schema": "cadflow.dataset.v1", "tasks": []})
    (tmp_path / "queries.jsonl").write_text("")
    release = ("manifest.json", "queries.jsonl")
    (tmp_path / "SHA256SUMS").write_text(
        "".join(f"{ds.digest(tmp_path / name)}  {name}\n" for name in release)
    )
    for name in (".git/HEAD", ".cache/huggingface/download/README.md.metadata"):
        ds.write(tmp_path / name, {})
    assert ds.verify(tmp_path)["verified"]
    ds.write(tmp_path / "tasks/cf_0001/SHA256SUMS", {})
    with pytest.raises(ValueError, match="inventory"):
        ds.verify(tmp_path)


def test_inconsistent_prompt_index(tmp_path):
    row = dict(task_id="cf_0001", title="Test", language="en", primary_domain="CAD",
               toolchain="freecad", native_edit=False, assets=[])
    ds.write(tmp_path / "manifest.json", {
        "schema": "cadflow.dataset.v1", "tasks": [dict(row, public_dir="tasks/cf_0001")]
    })
    (tmp_path / "queries.jsonl").write_text(json.dumps(dict(row, query="stale brief")) + "\n")
    (tmp_path / "tasks/cf_0001").mkdir(parents=True)
    (tmp_path / "tasks/cf_0001/task.md").write_text("updated brief")
    files = ("manifest.json", "queries.jsonl", "tasks/cf_0001/task.md")
    (tmp_path / "SHA256SUMS").write_text(
        "".join(f"{ds.digest(tmp_path / name)}  {name}\n" for name in files)
    )
    with pytest.raises(ValueError, match="Query differs"):
        ds.verify(tmp_path)


@pytest.mark.parametrize("projects, status, score", [
    ([], "rejected", 0),
    (["board_a", "board_b"], "evaluation_error", None),
])
def test_kicad_project_selection(tmp_path, contract, projects, status, score):
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    for name in projects:
        for suffix in (".kicad_pcb", ".kicad_sch"):
            (candidate / (name + suffix)).touch()
    work = tmp_path / "review"
    ev.init_review(DATA, "cf_0124", candidate, work)
    ev.accept(work)
    result = ev.score(work)
    assert result["status"] == status
    assert result["score_100"] == score
