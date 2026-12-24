"""Normalize quality by three; ordinary competent completion earns two."""
import copy
PROFILE='cadflow.functional_times_quality.v1'
POLICY={'schema':'cad.functional_times_quality.v1','functional_denominator':100,
        'quality_weights':{'engineering':1,'visual':1}}
def aggregate_components(contract,values):
    return values['functional']/100*(values['engineering']+values['visual'])/2
def aggregation_metadata(contract):
    return {'scoring_profile':PROFILE,'aggregation':copy.deepcopy(POLICY),
            'grade_ranges':{'functional':[0,1],'engineering':[0,1,2,3],'visual':[0,1,2,3]}}

SCALE_POLICY = {
    'schema': 'cad.global_quality3_acceptance.v1', 'functional': [0, 1], 'quality': [0, 1, 2, 3],
    'good_grade': 2, 'exceptional_grade': 3, 'normalization': 'sum(weight * grade / 3)',
    'unknown': 'null; never default to a grade', 'item_specific_anchors': False,
    'scope': 'Only this rubric, its stated objects, applicable states and public design obligations.',
    'full_credit_evidence_field': 'full_credit_evidence',
    'distribution': 'Ordinary good completion normally earns 2; no quota or target average.',
    'grades': {'0':'Absent or seriously defeated result',
               '1':'Partial or weak completion with clear consequential shortcomings in the specified quality',
               '2':'Good competent completion; minor imperfections do not materially undermine the specified quality',
               '3':'Exceptionally complete, virtually flawless execution supported by affirmative evidence'},
}
QUALITY_FIELDS = {'id','component','title','requirement','objects','states','allowed_alternatives',
                  'functional_boundary','weight','critical','critical_rationale','mode',
                  'public_source_quotes','public_requirement_quote','public_source_bindings','verification_stage'}

