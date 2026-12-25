<p align="center"><img src="docs/cadflow.png" width="80" alt="CADFlow capybara"></p>
<h1 align="center">CADFlow</h1>
<p align="center"><strong>Evaluating Multimodal Agents on Productivity Tasks via Professional CAD Workflows</strong></p>
<p align="center">
  <a href="https://cadflowbench.github.io/">Project Page</a> &nbsp;·&nbsp;
  <a href="https://arxiv.org/abs/2612.41332">Paper</a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/YuchiWang/CADFlow_Bench">Benchmark</a> &nbsp;·&nbsp;
  <a href="#download-the-benchmark">Download</a> &nbsp;·&nbsp;
  <a href="#evaluate-your-model">Evaluate your model</a> &nbsp;·&nbsp;
  <a href="#citation">Citation</a> &nbsp;·&nbsp;
  <a href="docs/quickstart_zh.md">中文指南</a>
</p>

**CADFlow** evaluates multimodal agents on **130 professional CAD assignments** across five domains. Given an engineering brief, drawings, specifications or an existing project, the agent delivers an editable **FreeCAD or KiCad** project and the requested exports. Native checks and independent inspection assess the result against **5,173 criteria**.

![CADFlow paper overview. Five application domains, the CAD workflow, and scores versus token use for twelve models.](docs/figures/overview.png)

*Figure 1 from the paper. CADFlow spans 130 tasks across five domains. The study compares twelve models on functional correctness, engineering quality and visual quality.*

## Download the benchmark

Get the evaluation code from [GitHub](https://github.com/wangyuchi369/CADFlow_Bench) and the full **CADFlow** dataset from [Hugging Face](https://huggingface.co/datasets/YuchiWang/CADFlow_Bench). Download the entire dataset repository: `queries.jsonl` contains the briefs and file metadata, while `tasks/` contains the input files and `evaluation/` contains the scoring contracts.

**1. Clone this repository and install the evaluator.** Use Linux x86-64 with Git, Bash and Python 3.12+.

```bash
git clone https://github.com/wangyuchi369/CADFlow_Bench.git CADFlow
cd CADFlow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[harbor]' huggingface_hub
```

**2. Download and verify all 130 tasks.** Run these commands from `CADFlow/`:

```bash
hf download YuchiWang/CADFlow_Bench --repo-type dataset --local-dir ../CADFlow-Dataset
cadflow verify ../CADFlow-Dataset
```

The verifier should report **130 tasks and 5,173 criteria**. For reproducibility, record the Git commit and pin the dataset revision with `hf download --revision`.

## Evaluate your model

Already have CAD files? [Skip to judging existing submissions](#use-your-own-agent-or-existing-submissions).

The [example runner](examples/evaluate.py) uses Harbor 0.23.0 with the Codex agent. It runs your model in a fresh generation environment, collects its files, then launches a separate vision-capable judge. If your model uses a different agent framework, [generate with your own harness](#use-your-own-agent-or-existing-submissions) and run only the judging stage.

### 1. Select the model and judge

Enter the ID of the model you want to test and the ID of a separate model that can inspect images. Run this command to check the dataset and preview the task selection:

```bash
read -r -p "Model under test: " MODEL
read -r -p "Independent vision judge: " JUDGE
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" \
  --task-id cf_0001 --output runs/plan --dry-run
```

This writes `runs/plan/plan.json` without starting Docker or calling either model. Use a new output directory for each command.

### 2. Run one task

For `cf_0001`, your model edits a FreeCAD project. The judge then inspects the saved files and images in a separate container.

1. **Connect the models.** The Codex agent calls both models through the OpenAI Responses API. Set `OPENAI_API_KEY` in your shell. If you use another provider, set `OPENAI_BASE_URL` to its API base URL. To use a different provider for the judge, set `JUDGE_OPENAI_BASE_URL` and `JUDGE_OPENAI_API_KEY`.
2. **Start Docker.** Build the [FreeCAD and KiCad environment](docs/harbor.md) once, then run the task using the model IDs you selected above.

```bash
docker build -t cadflow-tools:1.0 .
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" \
  --task-id cf_0001 --output runs/pilot
```

Open `runs/pilot/results/cf_0001.json` and check `status`, `score_100` and `observed.rubric_coverage`.

### 3. Run the full benchmark

```bash
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" \
  --all --output runs/benchmark
```

This runs the 130 tasks sequentially, one attempt per task. For the paper’s time and turn budgets, see [experiment settings](docs/harbor.md#experiment-settings). The runner updates `runs/benchmark/summary.json` after each completed review. If a job fails, inspect the corresponding trial under `jobs/`. A partial summary includes the unprocessed tasks in its missing count.

### Use your own agent or existing submissions

Prepare the public workspace for one task. Give the agent only this workspace and access to the required CAD application. Keep the dataset’s `evaluation/` directory outside its environment.

```bash
cadflow prepare --dataset ../CADFlow-Dataset --task-id cf_0001 \
  --output work/cf_0001
```

Run your agent on `work/cf_0001/task.md` and collect the contents of its output folder under `submissions/cf_0001/`. For this task, that directory should contain `model.FCStd`, `model.step`, `parts.csv`, `design_note.md` and the evidence views. Follow each brief’s [submission requirements](docs/dataset.md).

If you already have those files, start here with the judge configured and Docker image built.

```bash
python examples/evaluate.py --submissions submissions --judge-model "$JUDGE" \
  --task-id cf_0001 --output runs/review
```

Use `--all` when `submissions/` contains a directory for every task. For manual inspection and verdict entry, see [independent evaluation](docs/evaluation.md).

## Scoring

![Benchmark construction and evaluation. Native measurements and visual inspection supply evidence for the three scores.](docs/figures/protocol.png)

| Component | Criteria | Assessment |
| --- | ---: | --- |
| Functional correctness (F) | 3,867 | All binary checks in a functional unit must pass. |
| Engineering quality (E) | 638 | Reviewers grade design quality from 0 to 3 using measurements and images. |
| Visual quality (V) | 668 | Reviewers grade the visual evidence from 0 to 3. |

Fixed checks cover 340 functional criteria. The independent judge assesses the remaining 4,833 criteria. Each component is normalized to 0–100 over assessed weight. A critical F failure or a critical E/V grade below 2 caps the affected component at 60. After these caps, the task score is

**S = (F′ / 100) × (E′ + V′) / 2**

A confirmed missing, unreadable or empty primary project scores zero. An unresolved admission, critical cap or entirely unassessed component leaves the point score `null`. Report coverage and evidence bounds with the result.

To recompute a summary from saved results without rerunning the models:

```bash
cadflow aggregate --dataset ../CADFlow-Dataset \
  --results runs/benchmark/results/*.json --output runs/benchmark/summary.json
```

In `summary.json`, report `positive_mean` together with `zero_included_mean` and the counts `planned`, `scored`, `positive`, `zero` and `missing`. Both means exclude missing results. A single scored task leaves 129 missing. See the [scoring protocol](docs/scoring.md) for the full definitions.

## Citation

If you use CADFlow in your research, please cite our paper:

```bibtex
@misc{wang2026cadflowevaluatingmultimodalagents,
      title={CADFlow: Evaluating Multimodal Agents on Productivity Tasks via Professional CAD Workflows}, 
      author={Yuchi Wang and Xinyu Fang and Rongyao Fang and Tiancheng Gu and Weihao Yu and Xilin Wei and Yizhou Wang and Dayiheng Liu and Hongsheng Li and Shuai Bai},
      year={2026},
      eprint={2612.41332},
      archivePrefix={arXiv},
      primaryClass={cs.CL},
      url={https://arxiv.org/abs/2612.41332}, 
}
```

## License

The code uses the [MIT License](LICENSE). CADFlow contributors release the research figures and original benchmark data under [CC BY 4.0](LICENSES/CC-BY-4.0.txt). See the [software notices](THIRD_PARTY_NOTICES.md) and the dataset’s `THIRD_PARTY_NOTICES.md` for third-party terms.
