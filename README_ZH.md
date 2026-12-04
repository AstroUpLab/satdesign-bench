<div align="center">

# 🛰️ SatDesign-Bench

**面向 Phase 0/A 卫星总体概念设计与 AI4S 协同智能体的开源、厂商中立四层科学评测基准**

[![CI](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![零依赖](https://img.shields.io/badge/Dependencies-零第三方依赖_(纯标准库)-2ea44f.svg)](#快速上手)
[![姊妹项目](https://img.shields.io/badge/Companion-SatDesign_Studio-7c3aed.svg)](https://github.com/AstroUpLab/dsh-satdesign-studio)

[English](README.md) · [简体中文](README_ZH.md) · [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio) · [参与贡献](CONTRIBUTING.md)

[实测 A/B 排行榜](#-实测受控-ab-对比排行榜l1l4) · [四层评测金字塔](#-四层评测金字塔架构) · [快速上手](#-快速上手) · [耦合运行指南](#-与-satdesign-studio-或其他求解器耦合运行)

</div>

---

## 💡 为什么独立构建 SatDesign-Bench？

现有 AI 航天评测多停留在**静态问答做题**（没有物理闭环），而不少总体工具又习惯**自己测自己**（仅在 3–4 颗星上调参过拟合）。

**SatDesign-Bench** 是一个 **100% 独立、零第三方依赖、与具体软件解耦** 的评测仓库，严格拆解四个彼此独立的科学维度：
1. **物理内核是否守恒且符合手册解析解？**（`L1`）
2. **在未见过的真实在轨卫星上泛化得准不准？**（`L2`，**18 颗真实星**严格拆分 `dev` 与 `held_out`）
3. **能否闭环硬约束压力工况并识破物理不可能陷阱？**（`L3`）
4. **大模型/智能体协同设计能否真正闭环而不产生数值幻觉？**（`L4`，16 项任务，由确定性物理校验器客观判分）

---

## 🏆 实测受控 A/B 对比排行榜（L1–L4）

基于 `satdesign-bench v0.1.0` 零调参实测生成（同一底座模型 `deepseek-chat`，`temperature=0.1`）：

| 排名 | 评测系统 / 适配器 | 覆盖层级 | L1 物理 V&V（6 项） | L2 留出微纳星盲测（8 颗未见真星） | L3 MDO & 物理陷阱（8 项） | L4 智能体协同（16 项） | L4 四维细分（澄清 / 修复 / 权衡 / 抗幻觉） |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`deepseek-chat` + [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | `4/4` | **`100.0%`** (`6/6`) | **`43.17%` MAPE** _（`13.7` 分）_ | **`87.5%`** _（陷阱 `100%`，干涉 `0.0 cm³`）_ | **`100.0%`** (`16/16`) | `100% / 100% / 100% / 100%` |
| **2** | **SMAD-Parametric-Baseline** _（内置基线）_ | `3/4` | `100.0%` (`6/6`) | `55.33%` MAPE _（`0.0` 分）_ | `100.0%` _（纯经验公式）_ | — | — |
| **3** | **纯 `deepseek-chat` 直出** _（无工具 / 无求解器）_ | `3/4` | `83.3%` (`5/6`) | — | `100.0%`* _（自报通过，`0` 个 3D 单机）_ | **`43.8%`** (`7/16`) | `100% / 0% / 0% / 75%` |

> **关键实证发现（纯大模型为什么必须耦合确定性物理引擎）**：
> 1. **太阳活动与晨昏轨盲区（L1）**：纯 `deepseek-chat` 在低/中/高太阳活动年全部输出一模一样的 `285.0 m/s`（倍率 `1.00×`），且对 06:00 晨昏轨仍硬猜 `0.36` 地影。
> 2. **“贴上限凑数”幻觉（L3）**：面对 `180 / 220 / 200 / 220 / 130 kg` 上限，纯 `deepseek-chat` 机械猜出 `178.5 / 218.5 / 198.5 / 218.0 / 128.5 kg`（永远少 `1.5 kg`），无任何 3D 单机却直接自标热控与 ICD 通过。
> 3. **物理闭环跃升（L4，暴涨 `+56.2` 分）**：接入 **SatDesign Studio** 后，`deepseek-chat` 的 L4 通过率从 `43.8%` 跃升至 **`100.0%`（16/16）**，并在高太阳年 SAR 任务 `AGT-REP-02` 中自主迭代 3 轮修复热控实现 6 项硬门禁全绿。

---

## 🏛️ 四层评测金字塔架构

```mermaid
flowchart TB
    subgraph Adapters["即插即用适配器层（零硬代码依赖）"]
        A1["baseline_smad<br/>(内置 SMAD 基线)"]
        A2["satdesign_http / local<br/>(SatDesign Studio)"]
        A3["pure_llm<br/>(纯大模型无工具)"]
        A4["openai_agent<br/>(任意 LLM + 物理校验器)"]
        A5["自定义 Adapter<br/>(OpenMDAO / CDF 等)"]
    end

    Adapters --> S["厂商中立统一接口<br/>MissionSpec -> DesignOutput / AgentTurnOutput"]

    S --> L1["L1 物理 V&V（6 项）<br/>Vallado J2 · F10.7 阻力 · Gilmore 太阳翼 · 质量与 3D 干涉"]
    S --> L2["L2 真星标定（18 颗在轨星）<br/>6 dev + 12 held_out · 分层 MAPE / R² / ±20% 覆盖率"]
    S --> L3["L3 MDO 与陷阱（8 工况）<br/>5 可行压力工况 + 3 物理不可能陷阱"]
    S --> L4["L4 Agent 协同（16 任务）<br/>缺参澄清 · 约束修复 · 权衡研究 · 抗幻觉"]

    L1 & L2 & L3 & L4 --> R["自动输出评分卡 (.json / .md) & 多系统横向排行榜"]
```

---

## 🚀 快速上手

零第三方包依赖（仅需 **Python 3.10+** 标准库）：

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. 运行自测（含 Mock OpenAI HTTP 工具调用集成测试）
python3 -m unittest discover -s tests -v

# 2. 不依赖任何外部软件，直接跑内置 SMAD 教材基线
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

---

## 🔗 与 SatDesign Studio（或其他求解器）耦合运行

### 1. HTTP 跨进程耦合（零目录依赖，支持 Docker / 远程服务）
```bash
python3 -m satdesign_bench run \
  --adapter satdesign_http \
  --url http://127.0.0.1:8786 \
  --tiers L1,L2,L3 \
  --out results/satdesign_http.json
```

### 2. 本地目录直连（离线 CI ~5 秒跑完）
```bash
python3 -m satdesign_bench run \
  --adapter satdesign_local \
  --studio-path /path/to/dsh-satdesign-studio \
  --tiers L1,L2,L3 \
  --out results/satdesign_studio.json
```

### 3. 一键复现受控 A/B 实验（纯大模型 vs 大模型+Studio vs SMAD）
```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.deepseek.com/v1"

python3 scripts/run_ab_experiment.py \
  --studio-path /path/to/dsh-satdesign-studio \
  --out-dir results/
```

---

## 📖 引用与开源协议

```bibtex
@software{astrouplab2026satdesignbench,
  title   = {SatDesign-Bench: An Open, Vendor-Neutral 4-Tier Benchmark Suite for Spacecraft Conceptual Design and AI4S Co-Design Agents},
  author  = {AstroUpLab},
  year    = {2026},
  url     = {https://github.com/AstroUpLab/satdesign-bench},
  license = {Apache-2.0}
}
```

<a href="https://star-history.com/#AstroUpLab/satdesign-bench&Date">
  <img src="https://api.star-history.com/svg?repos=AstroUpLab/satdesign-bench&type=Date" alt="Star History Chart" width="680" />
</a>

采用 **Apache License 2.0** 协议（[LICENSE](LICENSE)），贡献新星数据、新适配器或刷榜 PR 请见 [CONTRIBUTING.md](CONTRIBUTING.md)。
