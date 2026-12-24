# Local Harbor generation and independent judging

Harbor 0.23.0 runs generation and evaluation in separate containers. The
generator receives the brief and its inputs. The judge receives the submitted
project, the original inputs and the evaluation contract.

## Experiment settings

The paper uses Codex CLI for the two GPT models and Claude Code for the other
ten models. Each generation run uses the highest reasoning effort supported by
the model, with a 12-hour limit and up to 500 turns. GPT-6 Astra judges the
submissions. The example exports a 12-hour timeout. Set reasoning effort and
the turn limit in your agent harness when reproducing the paper.

## Installation and native image

Use Linux x86-64, Python 3.12+, a working Docker daemon and provider credentials
for the agent/model you select. The example needs no GPU.

```bash
python -m pip install -e '.[harbor]'
docker build -t cadflow-tools:1.0 .
```

The Dockerfile uses public Ubuntu, FreeCAD and KiCad package sources, plus Node
22.17.0. FreeCAD 1.1.3 runs in a separate conda-forge environment; KiCad 9
uses the system Python. The build checks both native tools and records versions
under `/opt/cadflow-runtime/`. Freeze the
built image by digest when comparing runs. Supply a compatible custom image with
`--image` if you need an already validated native tool environment.

## Generate

```bash
cadflow export-harbor --dataset ../CADFlow-Dataset --task-id cf_0001 \
  --stage generate --output work/generation
harbor run -p work/generation/cf_0001 --env docker \
  -a codex --ak version=0.147.0 -m 'provider/model'
```

Replace `provider/model` with an alias supported by your provider and configure
its credentials in your shell. Claude Code can be selected with
`-a claude-code --ak version=2.1.220`.
Omit `--task-id` to export all 130 tasks. Run a small pilot before the full set.

FreeCAD tasks expose a public stdio MCP `execute_code` tool. It runs native
FreeCAD/Python and can return a saved PNG through `image_path`. Calls use fresh
processes: explicitly reopen the project and save before returning. `cadflow-native`
is also available. KiCad tasks use native CLI/Python tools.

Generation reads `/workspace/inputs/` and writes `/workspace/output/`. Harbor
collects that directory as a trial artifact, usually under
`artifacts/workspace/output/`. Use the directory containing `model.FCStd`, or the
KiCad project files, as the candidate root. The generation verifier writes the file hashes to `export.json`.

## Judge the collected candidate

```bash
cadflow export-harbor --dataset ../CADFlow-Dataset --task-id cf_0001 \
  --stage judge --candidate path/to/trial/artifacts/workspace/output \
  --output work/judge
harbor run -p work/judge/cf_0001 --env docker \
  -a codex --ak version=0.147.0 -m 'provider/judge-model'
```

Use a vision-capable independent judge model. The exporter creates a fresh review
and the judge image runs fixed native acceptance before the agent starts. The
agent reads this decision before grading. A rejected or unavailable delivery
needs no agent rubric judgments. Accepted candidates receive the remaining
native and image-based review. The judge task's verifier revalidates evidence,
restores program-owned results and aggregates the score.

The verifier writes `result.json` and `reward.json`; Harbor also collects the
review directory including evidence and the ledger. Numeric scores are exported
as `reward = score_100 / 100`. An unresolved result exports only
`score_available: 0`. Combine the collected `result.json` files with
`cadflow aggregate` to obtain the positive mean, zero-inclusive mean and coverage.
