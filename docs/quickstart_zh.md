# 中文使用说明

CADFlow 包含 130 道完整工程任务、5,173 条评分项：118 道 FreeCAD、12 道
KiCad，中英文各 65 道。任务和附件在 CADFlow-Dataset，独立评分工具在 CADFlow。

[项目主页](index.md) · [论文摘要](paper.md) · [Hugging Face 数据集](https://huggingface.co/datasets/YuchiWang/CADFlow_Bench) · [GitHub 评测代码](../README.md)

## 下载和安装

从 GitHub 获取评测代码，从 Hugging Face 下载完整题集。`queries.jsonl` 只有题面和文件信息；评测还需要 `tasks/` 下的附件和 `evaluation/` 下的评分合同。

在 Linux x86-64 上准备好 Git、Bash 和 Python 3.12 或更新版本。

```bash
git clone https://github.com/wangyuchi369/CADFlow_Bench.git CADFlow
cd CADFlow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[harbor]' huggingface_hub
hf download YuchiWang/CADFlow_Bench --repo-type dataset --local-dir ../CADFlow-Dataset
cadflow verify ../CADFlow-Dataset
```

校验结果应显示 130 道题、5,173 条评分项。

## 用已有模型跑评测

先填写待测模型和独立评审模型的 ID。评审模型需要能看图。这一步只校验数据并生成执行计划，不启动 Docker，也不调用模型。

```bash
read -r -p "待测模型 ID: " MODEL
read -r -p "独立评审模型 ID: " JUDGE
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" --task-id cf_0001 --output runs/plan --dry-run
```

以 `cf_0001` 为例，待测模型要修改一个 FreeCAD 工程，评审模型再检查保存的文件和图片。这个示例用 Docker 运行 CAD 软件，用 Codex 智能体通过 OpenAI Responses API 调用两个模型。

在终端设置 `OPENAI_API_KEY`。如果使用其他支持该接口的服务商，再设置 `OPENAI_BASE_URL`。启动 Docker 后，先构建镜像并跑一道题。确认结果后再跑全集，每次使用新目录。

```bash
docker build -t cadflow-tools:1.0 .
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" --task-id cf_0001 --output runs/pilot
python examples/evaluate.py --model "$MODEL" --judge-model "$JUDGE" --all --output runs/benchmark
```

查看 `runs/pilot/results/cf_0001.json` 的 `status`、`score_100` 和评审覆盖率。全量汇总写入 `runs/benchmark/summary.json`。

## 接入自己的智能体或评测已有成品

```bash
cadflow prepare --dataset ../CADFlow-Dataset --task-id cf_0001 --output work/cf_0001
```

只把导出的任务目录交给生成模型。完整数据包中的 evaluation 目录供独立评测使用，
不能暴露给生成模型。题目要求的原生工程、交换格式、BOM 和说明应保存到同一个
提交目录，遵守题面中的文件名要求。

已有成品时，把这道题的文件直接放在 `submissions/cf_0001/` 下，配置评审模型并构建镜像后执行：

```bash
python examples/evaluate.py --submissions submissions --judge-model "$JUDGE" --task-id cf_0001 --output runs/review
```

[Harbor 示例](harbor.md)使用公开 Harbor 0.23.0 和本地 Docker，分别运行生成与
独立评审。FreeCAD 使用原生 Python/GUI，KiCad 使用命令行与 pcbnew。模型服务和
凭据由运行者自行配置。也可以使用其他生成框架，再将成品目录交给评分工具。

## 读懂成绩

评测先做原生交付验收，再由独立评审检查其余条目。F 采用功能单元内全部通过的
规则；E/V 分别为 0–3 分，通常良好完成为 2，充分证据支持的近乎完美完成为 3。
关键 F 失败、关键 E/V 为 0 或 1 时，仅对应类别封顶 60。

总分为 `S = (F′ / 100) × (E′ + V′) / 2`。未知证据保持 null，并报告覆盖率和
上下界。主均分仅统计正分，同时列出正分、零分、缺分数量和含零均分。

具体步骤与证据格式见[评测说明](evaluation.md)。
