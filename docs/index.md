# CADFlow

**Evaluating Multimodal Agents on Productivity Tasks via Professional CAD Workflows**

[Paper](paper.md) · [GitHub](../README.md) · [Hugging Face](https://huggingface.co/datasets/YuchiWang/CADFlow_Bench) · [Download benchmark](../README.md#download-the-benchmark) · [Evaluate your model](../README.md#evaluate-your-model)

Can an agent turn a design brief, drawings and an existing project into an editable engineering deliverable? CADFlow tests this on **130 assignments** in five domains, from mechanical assemblies to printed circuit boards.

![The five CADFlow domains, a complete task and the twelve-model comparison.](figures/overview.png)

## Run the benchmark

1. [Download the complete dataset](../README.md#download-the-benchmark). It includes 65 English and 65 Chinese assignments, their input files and independent evaluation contracts.
2. [Run your model](../README.md#evaluate-your-model) on one task, then expand to all 130. If you use another agent framework, [submit its saved projects](../README.md#use-your-own-agent-or-existing-submissions).
3. [Read the results](../README.md#scoring). Native checks and an independent judge assess functional correctness, engineering quality and visual quality across 5,173 criteria.

## Explore the tasks

Use `cadflow list ../CADFlow-Dataset` to browse the tasks and [inspect their inputs](dataset.md).

## Research

[Read the abstract](paper.md#abstract) for the study design and findings. The best agent in the study scored 71.93 out of 100. Most models scored below 50.
