# Independent evaluation

A generation harness produces the project. A separate reviewer receives the
public brief, its attachments, the submitted project and the evaluation contract.
The reviewer uses native tools and image inspection to grade only the assigned
rubrics. `cadflow` implements acceptance, evidence validation, immutable records
and score aggregation with Python's standard library.

## 1. Create a review and run native acceptance

```bash
cadflow init-review --dataset ../CADFlow-Dataset --task-id cf_0001 \
  --candidate submissions/cf_0001 --output runs/cf_0001 \
  --evaluator independent-judge --attempt 1
cadflow accept --work runs/cf_0001 --freecad-process
```

`--freecad-process` invokes FreeCAD through `cadflow-native`, which runs a macro
inside the native GUI application, with Xvfb when no display exists. Set
`FREECAD_BIN` if FreeCAD is outside PATH. A compatible local XML-RPC endpoint
can be selected with `--rpc-url` instead. It must provide `execute_code(code)`
returning `success` and captured `message`. KiCad uses `kicad-cli` and its
`pcbnew` Python module; set `KICAD_PYTHON` for a different interpreter.

Use FreeCAD 1.1.3 and KiCad 9. The input projects use FreeCAD 1.1 object types.
Preserve the exact
installed versions in the run record. A missing native dependency yields unknown,
not a passing check. Once acceptance is written it is immutable; use a new
review directory after fixing missing tools. Do not rewrite a failed attempt.

Read `evidence/programmatic/report.json`. A rejected or unavailable admission
ends review without agent E/V records. An accepted admission permits review.

## 2. Collect evidence and commit verdicts

Read `JUDGE_POLICY.md` and `assets/private/contract.json` in the review. Inspect
`assets/candidate/` without changing it. Store measurements and images under
`evidence/`. PNG images should be at most 1200 pixels per side when presented
to the reviewer; preserve originals and use documented tiles for detailed claims.

Create a record JSON using a real assigned rubric ID and actual evidence paths:

```json
{
  "target": "F-U01-C1",
  "score": 1,
  "rationale": "Explain the checked requirement and the observed result.",
  "evidence": [{
    "kind": "native_measurement",
    "path": "evidence/measurement.json",
    "observation": "Identify the actual object, state and measured value."
  }]
}
```

```bash
cadflow record --work runs/cf_0001 --record verdict.json
```

The CLI supplies task/candidate/evaluator/attempt identity, verifies the rubric
owner, hashes each cited file and freezes evidence bytes. For unresolved facts,
set `score` to null and add `unknown_reason`. A known E grade needs both native
measurement and image evidence. A known V grade needs image evidence. Grade 3
also needs `full_credit_evidence` with item-specific affirmative support.

Inspect the submitted geometry directly. Open each cited image and keep the
measurements and views with the review so others can check the verdicts.

## 3. Score and summarize

```bash
cadflow score --work runs/cf_0001
cadflow aggregate --dataset ../CADFlow-Dataset \
  --results runs/cf_0001/result.json --output runs/summary.json
```

`result.json` contains the observed score, full-evidence bounds, category gates,
unit states, unknown targets, track coverage and delivery status. `score` never
substitutes a model judgment for a missing rubric. Complete all assigned records,
including justified nulls, before reporting a completed review.

The aggregate command checks unique task identities and includes all manifest
tasks in planned coverage. It reports positive-score and zero-inclusive means,
with zero and missing counts.
