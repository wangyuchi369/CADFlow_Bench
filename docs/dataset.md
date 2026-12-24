# Dataset and submissions

The companion file bundle is organized as follows:

```text
CADFlow-Dataset/
  README.md                 # Hugging Face dataset card
  manifest.json             # release, task metadata, counts and asset hashes
  queries.jsonl             # 130 public query records
  SHA256SUMS
  tasks/cf_0001/
    task.md                 # complete engineering brief
    GENERATION_POLICY.md
    assets/                 # supplied files, when present
  evaluation/
    judge_policy.md
    eda_judge_policy.md
    cf_0001/contract.json    # evaluation-only rubrics and native check settings
```

Public task IDs range from `cf_0001` to `cf_0130`. Each JSONL row includes task ID,
title, language, domain, native toolchain, native-edit flag, full query and asset
records. Asset paths are relative to the task directory. The manifest additionally
locates each evaluation contract. JSONL is UTF-8 with one record per line.

A prepared generation workspace contains public files and `input.json`; it never
copies the evaluation directory. Do not give the generation agent the entire
dataset bundle, its contracts, or a parent mount containing those files.

## Submission directory

Use one directory per task, containing exactly the delivered outputs with their
relative dependencies. FreeCAD tasks require `model.FCStd` at its root and any
specified STEP, BOM, notes and evidence views alongside it. KiCad tasks preserve
the required project, schematic, PCB, libraries and exports at the task's stated
paths. A directory called `output/` in the agent workspace is the submission
root; pass its contents directly to `--candidate`, not its parent.

The evaluator copies the submission and binds its file hashes to the review.
It performs destructive inspections only on a temporary copy. Symlinks are
rejected. Each new candidate or native-check retry needs a fresh review directory.
KiCad projects with multiple equally plausible primary schematic/PCB pairs need
a source-bound native project designation; ambiguous identity remains unknown.

