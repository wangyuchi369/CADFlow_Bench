# CADFlow: Evaluating Multimodal Agents on Productivity Tasks via Professional CAD Workflows

[Paper](https://arxiv.org/abs/2612.41332) · [Project Page](https://cadflowbench.github.io/) · [GitHub](../README.md) · [Hugging Face](https://huggingface.co/datasets/YuchiWang/CADFlow_Bench) · [Download benchmark](../README.md#download-the-benchmark) · [Evaluate your model](../README.md#evaluate-your-model)

## Abstract

Multimodal large language models are increasingly deployed as agents for professional work, making it essential to evaluate whether advances in their capabilities translate into reliable completion of workflows traditionally carried out by human experts. We study this question through computer-aided design (CAD), a representative productivity domain that demands visual-spatial reasoning and long-horizon tool use while providing explicit constraints for reliable evaluation. However, existing CAD benchmarks largely focus on simple parts and isolated operations, leaving complete professional workflows underexplored. We therefore introduce CADFlow, a benchmark of 130 professional CAD assignments spanning five domains, from mechanical design and architecture to circuit and PCB design. Each assignment pairs a detailed engineering brief with heterogeneous materials, such as drawings, specifications, and existing native CAD projects, requiring agents to coordinate interdependent operations in native CAD environments to deliver a coherent design. To evaluate these open-ended deliverables, we combine programmatic checks of explicit constraints with independent agent inspection, scoring functional correctness, engineering quality, and visual quality separately. Experiments across twelve frontier (M)LLMs show that even the strongest agent reaches only 71.93 out of 100, and most score below 50. While current models can often construct plausible basic geometry, they struggle to maintain coherence across long-horizon workflows and satisfy professional assembly and manufacturing requirements.

![CADFlow: five domains, design workflow and model performance.](figures/overview.png)

*Figure 1. Left: professional assignments across five domains. Right: the workflow from reference materials to native deliverables, and the trade-off between model scores and reported token use.*

## Evaluation protocol

The study compares twelve models. To interpret the reported mean, read the [scoring protocol](../README.md#scoring) alongside the counts of positive, zero and missing results.

## Citation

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
