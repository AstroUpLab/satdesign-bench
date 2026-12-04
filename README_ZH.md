<div align="center">

# 🛰️ SatDesign-Bench

**面向 Phase 0/A 卫星总体概念设计与 AI4S 智能体协同设计的独立四层科学评测基准**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-零第三方依赖_(纯标准库)-2ea44f.svg)](#快速上手)

[English](README.md) · [简体中文](README_ZH.md)

</div>

---

## 为什么独立开发 SatDesign-Bench？

很多 AI4S / 卫星设计项目要么只测**静态问答做题**（没有物理闭环），要么**自己当裁判测自己**（只在 3–4 颗星上调参过拟合）。

**SatDesign-Bench** 是一个**100% 独立、零第三方依赖、与具体软件解耦**的开源评测仓库，把“物理算得对不对”、“像不像真实卫星”、“能不能识破物理陷阱”和“大模型会不会胡说八道”严格拆分为 4 层：

| 层级 | 名称 | 测什么 | 核心量化指标 |
| :---: | :--- | :--- | :--- |
| **L1** | **物理内核 V&V 与守恒层** | 独立航天手册解析解（Vallado $J_2$ SSO 倾角、开普勒周期、地影占比、F10.7 太阳活动阻力单调性、Gilmore 双侧太阳翼辐射平衡、质量守恒残差、独立 3D AABB 碰撞与质心核查） | 通过率（`%`）、守恒误差（`%`）、独立 3D 干涉体积（`cm³`） |
| **L2** | **18 颗真实在轨星留出盲测层** | 18 颗公开资料齐全的在轨商业/科研星，严格划分为 `dev`（6 颗）与 `held_out`（12 颗盲测，严禁调参），按量级分层（`<20 kg` 立方星、`30–250 kg` 微纳星、`250–500 kg` 小卫星） | 留出集 `MAPE`、中位误差、系统偏差、`R²`、`±20%` 区间覆盖率 |
| **L3** | **MDO 边界压力与物理陷阱层** | 5 个可行多学科压力算例（FireSat、太阳高年 SAR、Ka 宽带通信、太空制药返回舱、极限轻量化 EO）+ **3 个物理不可行陷阱**（25 kg SAR+返回舱、5 万美元 SAR、260 km 10 年低轨） | 可行通过率（`%`）、**陷阱拦截率（`%`）**、平均求解耗时（`ms`） |
| **L4** | **AI Agent 协同与抗幻觉层** | **16 个多维 Agent 任务**（缺参澄清、多约束修复、多路径权衡、防幻觉与 Phase 0/A 边界诚实性），以确定性物理求解器作为客观裁判 | 物理门禁 `Pass@1`、数值对齐抗幻觉率（`≤1.5%`）、诚实拒答率 |

---

## 实测基线排行榜（L1–L3 真实运行结果）

零调参直接运行 `satdesign-bench v0.1.0` 生成：

| 排名 | 系统 / 适配器 | 综合分 | L1 物理 V&V | L2 真实星留出盲测（微纳星 MAPE） | L3 MDO & 物理陷阱 | L4 Agent 评测 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| 1 | **SatDesign-Studio-Local** | **67.1** | `100.0%` (`6/6`) | `13.7%` (`43.17%` MAPE) | `87.5%` (`7/8`, 陷阱 `100%`) | _通过 `--tiers L4` 运行_ |
| 2 | **SMAD-Parametric-Baseline** | **66.7** | `100.0%` (`6/6`) | `0.0%` (`55.33%` MAPE) | `100.0%` (`8/8`, 陷阱 `100%`) | — |

> **科学解读**：在 100 kg 级商业微纳卫星上（`Capella +0.5%`、`StriX-α +7.5%`、`QPS-SAR +7.9%`、`ICEYE +16.8%`、`Carbonite-2 -19.3%`），SatDesign Studio 显著优于教材级 SMAD 参数基线（留出集 MAPE 领先 >12 个百分点）；同时 L2 诚实地暴露了现有 COTS 目录在 `3U/6U` 立方星与 `400 kg` 级小卫星上的域外短板，直接指导后续迭代。

---

## 快速上手（零依赖，可完全独立运行）

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. 运行评测框架自测
python3 -m unittest discover -s tests -v

# 2. 不依赖任何外部软件，直接跑内置 SMAD 教材基线
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

---

## 与 SatDesign Studio 耦合运行的 3 种方式

### 方式 A：HTTP 接口耦合（零目录/代码耦合，适合 Docker 或跨机器评测）

```bash
# 终端 1（在 satellite_design 仓库启动服务）：
python3 -m satdesign.server --host 127.0.0.1 --port 8786

# 终端 2（在 satdesign-bench 仓库发起评测）：
python3 -m satdesign_bench run \
  --adapter satdesign_http \
  --url http://127.0.0.1:8786 \
  --tiers L1,L2,L3 \
  --out results/satdesign_http.json
```

### 方式 B：本地仓库路径耦合（离线 CI 秒级直连，不改主软件一行代码）

```bash
python3 -m satdesign_bench run \
  --adapter satdesign_local \
  --studio-path /path/to/satellite_design \
  --tiers L1,L2,L3 \
  --out results/satdesign_studio.json

# 一键汇总生成横向对比排行榜 Markdown
python3 -m satdesign_bench leaderboard \
  results/baseline_smad.json \
  results/satdesign_studio.json \
  --out results/LEADERBOARD.md
```

### 方式 C：L4 大模型 Agent 横向评测（支持 DeepSeek / GPT / Claude / Qwen / Ollama）

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.deepseek.com/v1"

python3 -m satdesign_bench run \
  --adapter openai_agent \
  --verifier-adapter satdesign_local \
  --studio-path /path/to/satellite_design \
  --model deepseek-chat \
  --tiers L4 \
  --out results/l4_deepseek_chat.json
```

---

## 协议与数据来源

采用 **Apache License 2.0** 开源协议（详见 [LICENSE](LICENSE)）。[`datasets/flight_missions.json`](datasets/flight_missions.json) 中 18 颗真实卫星指标均来自 ESA eoPortal、FCC 公开申报文件、厂商公开数据手册与 SMAD 教材。
