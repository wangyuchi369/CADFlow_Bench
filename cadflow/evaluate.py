"""Evidence-backed evaluation without a hosted execution service."""
from pathlib import Path
from .dataset import read, write, task, copy_directory
from .scoring.evidence import commit_record, load_records
from .scoring.programmatic import run_checks, protected_records, inventory
from .scoring.routes import canonical_hash
from .scoring.protocol import summarize
from .scoring.observed import aggregate_observed

def init_review(dataset, task_id, candidate, output, evaluator='independent-judge', attempt='1'):
    dataset, candidate, output = Path(dataset), Path(candidate), Path(output)
    if output.exists():
        raise FileExistsError(output)
    row = task(dataset,task_id)
    candidate_hash = canonical_hash(inventory(candidate))
    output.mkdir(parents=True)
    copy_directory(candidate, output/'assets/candidate')
    copy_directory(dataset/row['public_dir'],output/'assets/public')
    contract=read(dataset/row['contract'])
    write(output/'assets/private/contract.json',contract)
    policy='eda_judge_policy.md' if row['toolchain'].startswith('kicad') else 'judge_policy.md'
    (output/'JUDGE_POLICY.md').write_text((dataset/'evaluation'/policy).read_text())
    identity={'task_id':task_id,'candidate_id':candidate_hash,'evaluator_id':evaluator,'attempt_id':attempt}
    write(output/'evaluation_context.json',{'identity':identity,'toolchain':row['toolchain']})
    return identity

def context(work):
    work=Path(work)
    return read(work/'assets/private/contract.json'),read(work/'evaluation_context.json')['identity']

def accept(work, rpc=None, kicad_cli=None):
    c,identity=context(work)
    return run_checks(c,Path(work),identity,rpc=rpc,kicad_cli=kicad_cli)

def record(work, value):
    work=Path(work);c,identity=context(work)
    value={**value,**identity,'schema':c['schema'],'kind':'rubric'}
    return commit_record(c,value,work,work/'ledger',identity['candidate_id'],freeze_evidence=True)

def score(work):
    work=Path(work);c,identity=context(work)
    if canonical_hash(inventory(work/'assets/candidate')) != identity['candidate_id']:
        raise ValueError('Candidate no longer matches the review identity')
    program=protected_records(c,work,identity)
    if not program:
        raise ValueError('Run acceptance before scoring')
    rows=load_records(c,work/'ledger',identity['candidate_id'],evidence_root=work)
    for row in rows.values():
        if any(row.get(k)!=v for k,v in identity.items()):
            raise ValueError('Foreign evaluator or attempt in ledger')
    rows.update(program)
    strict=summarize(c,rows)
    observed=aggregate_observed(c,strict)
    result={'schema':'cadflow.result.v1','identity':identity,'release':'cadflow-1.0.0',
            'contract_sha256':canonical_hash(c),'score_100':observed['score_100'],
            'status':strict['admission']['status'] if strict['admission']['status']!='accepted' else observed['status'],
            'observed':observed,'full_evidence':strict}
    write(work/'result.json',result)
    return result

def aggregate(results, planned):
    by_id={}
    for path in results:
        r=read(path)
        if r.get('schema')!='cadflow.result.v1' or r.get('release')!='cadflow-1.0.0':
            raise ValueError('Unsupported result schema or release')
        tid=r['identity']['task_id']
        if tid not in planned or tid in by_id:
            raise ValueError('Foreign or duplicate task result: '+tid)
        v=r['score_100']
        import math
        if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100+1e-6):
            raise ValueError('Invalid task score')
        by_id[tid]=r
    values={t:by_id[t]['score_100'] if t in by_id else None for t in planned}
    known=[v for v in values.values() if v is not None];positive=[v for v in known if v>0]
    return {'schema':'cadflow.leaderboard.v1','planned':len(planned),'scored':len(known),
            'positive':len(positive),'zero':sum(v==0 for v in known),'missing':len(planned)-len(known),
            'positive_mean':sum(positive)/len(positive) if positive else None,
            'zero_included_mean':sum(known)/len(known) if known else None,
            'task_scores':values}
