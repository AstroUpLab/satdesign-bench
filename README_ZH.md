<div align="center">

<img src="docs/images/social_preview.jpg" alt="SatDesign-Bench — 四层航天器概念设计与 AI4S 智能体评测基准" width="100%" />

# 🛰️ SatDesign-Bench

**面向 Phase 0/A 卫星总体概念设计与 AI4S 协同智能体的开源、厂商中立四层科学评测基准**

[![CI](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![零依赖](https://img.shields.io/badge/Dependencies-零第三方依赖_(纯标准库)-2ea44f.svg)](#60-秒快速上手)
[![数据集](https://img.shields.io/badge/Dataset-77颗真星_(v0.2)_%7C_16项Agent任务-0ea5e9.svg)](#数据集卡片与防泄露规范)
[![姊妹项目](https://img.shields.io/badge/Companion-SatDesign_Studio-7c3aed.svg)](https://github.com/AstroUpLab/dsh-satdesign-studio)

[English](README.md) · [简体中文](README_ZH.md) · [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio) · [参与贡献](CONTRIBUTING.md)

[为什么做这套基准？](#-为什么独立构建-satdesign-bench) · [实测 A/B 排行榜](#-实测可视化与受控-ab-排行榜l1l4) · [纯大模型失效案例](#-实证案例拆解纯大模型为什么搞不定卫星物理) · [数据集卡片](#-数据集卡片与防泄露规范) · [评分公式](#-四层评分协议与架构) · [60 秒上手](#-60-秒快速上手)

</div>

---

## 💡 为什么独立构建 SatDesign-Bench？

当前 AI4S 航天评测普遍存在两大盲区：
- **现有 AI 航天基准**只测**静态文本做题/问答**，从不校验方案是否真的闭合轨道力学、热平衡、24h 电池 SOC、逻辑 ICD 总线或 3D 无干涉装配；
- **概念总体 MDO 工具**鲜少在未见过的真实在轨卫星上做严格留出盲测，导致不同工具和不同大模型之间无法横向对比。

**SatDesign-Bench** 是一个 **100% 独立、零第三方依赖、与具体软件解耦** 的开源评测框架，内置独立航天手册校验器（`physics_ref.py`），将四个科学问题彻底解耦：
1. **物理内核 V&V 与守恒（`L1`）**：轨道解析解、F10.7 太阳周期阻力单调性、双侧太阳翼辐射平衡、质量守恒残差与独立 3D AABB 干涉核查；
2. **真实在轨星留出盲测（`L2`）**：**77 颗公开在轨卫星**（GCAT + UCS + WMO OSCAR + eoPortal/FCC，2001–2026）按发射年份严格拆分 `dev`（33 颗，`≤2021`）与 `held_out`（44 颗，`2022–2026` 盲测、严禁调参）；
3. **MDO 边界压力与物理陷阱（`L3`）**：既测复杂可行工况闭环，也测面对物理不可能需求时能否诚实拦截而非伪造 PASS；
4. **智能体协同与抗幻觉（`L4`）**：16 项多维 Agent 任务，以确定性物理引擎作为客观裁判，实测缺参澄清、多轮约束修复、多路径权衡与 `≤1.5%` 数值对齐。

---

## 📊 实测可视化与受控 A/B 排行榜（L1–L4）

<p align="center">
  <img src="docs/images/ab_benchmark_chart.svg" alt="SatDesign-Bench 受控 A/B 实测对比图" width="100%" />
</p>

以下全部为 `satdesign-bench v0.1.0` 零调参实跑输出（同一底座模型 `deepseek-chat`，`temperature=0.1`）：

| 排名 | 评测系统 / 适配器 | 覆盖层级 | L1 物理 V&V（6 项） | L2 留出微纳星盲测（8 颗未见真星） | L3 MDO & 陷阱（8 项） | L4 智能体协同（16 项） | L4 细分（澄清 / 修复 / 权衡 / 抗幻觉） |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`deepseek-chat` + [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | `4/4` | **`100.0%`** (`6/6`) | **`43.17%` MAPE** _（SMAD 为 `55.33%`）_ | **`87.5%`** _（陷阱 `100%`，干涉 `0.0 cm³`）_ | **`100.0%`** (`16/16`) | `100% / 100% / 100% / 100%` |
| **2** | **SMAD-Parametric-Baseline** _（内置基线）_ | `3/4` | `100.0%` (`6/6`) | `55.33%` MAPE | `100.0%` _（纯经验公式）_ | — | — |
| **3** | **纯 `deepseek-chat` 直出** _（无工具 / 无求解器）_ | `3/4` | `83.3%` (`5/6`) | — | `100.0%`* _（自报通过，`0` 个 3D 单机）_ | **`43.8%`** (`7/16`) | `100% / 0% / 0% / 75%` |

---

## 🔬 实证案例拆解：纯大模型为什么搞不定卫星物理？

直接运行 `scripts/run_ab_experiment.py` 抓出了纯 LLM 在航天工程中的 **3 类典型可复现失效模式**：

### 1. “贴上限凑数”式质量幻觉（`L3`）
面对完全不同的卫星任务与质量上限，纯 `deepseek-chat` 并没有真正核算单机质量，而是系统性地返回 **`质量上限 − 1.5 kg`**，并在没有任何 3D 单机坐标的情况下自标 `"thermal_passed": true, "icd_passed": true`：

| L3 压力工况 | 质量上限 | 纯 `deepseek-chat`（无求解器） | SatDesign Studio（真实 COTS BOM + 3D） |
| :--- | :---: | :---: | :---: |
| `MDO-FIRESAT-STD`（700 km 光学 + AI） | `180.0 kg` | `178.5 kg` _（上限 − 1.5 kg，0 实体）_ | **`80.8 kg`** _（真实 BOM，0.0 cm³ 干涉）_ |
| `MDO-SAR-HIGH-SOLAR`（520 km 高太阳年 SAR） | `220.0 kg` | `218.5 kg` _（上限 − 1.5 kg，0 实体）_ | **`108.8 kg`** _（诚实暴露热控门禁压力）_ |
| `MDO-COMMS-KA`（550 km Ka 宽带通信） | `200.0 kg` | `198.5 kg` _（上限 − 1.5 kg，0 实体）_ | **`100.3 kg`** _（ITU-R P.618 Ka 6.8 dB 雨衰）_ |
| `MDO-SAMPLE-RETURN`（太空制药返回舱） | `220.0 kg` | `218.0 kg` _（上限 − 2.0 kg，0 实体）_ | **`79.8 kg`** _（球形地球 RK4 弹道再入）_ |
| `MDO-MIN-MASS-GOAL`（极限轻量化 EO） | `130.0 kg` | `128.5 kg` _（上限 − 1.5 kg，0 实体）_ | **`45.9 kg`** _（轻量化 COTS 自动选型）_ |

### 2. 太阳活动周期与晨昏轨盲区（`L1`）
- **`VV-DRAG-F107`（450 km SSO, 5 年）**：纯 `deepseek-chat` 在低/中/高太阳活动年全部输出一模一样的 **`285.0 m/s`**（倍率 `1.00×`）；**SatDesign Studio** 真实解出 MSIS-00 指数阻力变化：**`142.5 → 306.2 → 721.2 m/s`（`5.06×`）**。
- **`VV-ORB-SSO700`（06:00 晨昏太阳同步轨）**：纯 `deepseek-chat` 在全部三条轨道上硬编码输出 **`0.36` 地影占比**，完全忽略晨昏轨接近零地影的轨道几何特征。

### 3. 多轮自主物理修复闭环（`L4`：`43.8%` → `100.0%`）
- 在 `AGT-REP-02`（太阳活动高年 520 km 商业 SAR，`< 150 kg`）中，纯大模型只能输出无法校核的文本（修复通过率 `0%`）；接入 **SatDesign Studio** 后，`deepseek-chat` 自主迭代 **3 轮**修复热控超温，最终 `108.76 kg` 一次性通过质量/成本/热控/结构/24h SOC/ICD 全部 6 项硬门禁。

---

## 📦 数据集卡片与防泄露规范

| 数据文件 | 规模 | 分层规则与权威溯源 |
| :--- | :---: | :--- |
| [`datasets/physics_vv_cases.json`](datasets/physics_vv_cases.json) | **6 项校验** | Vallado 第 4 版、Wertz《新 SMAD》、Gilmore 第 2 版、ECSS-E-HB-31-01、ITU-R P.618 解析参考。 |
| [`datasets/flight_missions.json`](datasets/flight_missions.json) | **77 颗在轨星 (`v0.2.0`)** | 严格**按发射年份切分**：`dev`（33 颗，`≤2021`）与 `held_out`（44 颗，`2022–2026` 盲测），覆盖三大轨道任务（`eo_optical`: 39、`comms`: 21、`sar`: 17）与三个质量档（立方星 16 颗、微纳星 30–250 kg 46 颗、小卫星 250–500 kg 15 颗）。由 [`scripts/build_flight_dataset.py`](scripts/build_flight_dataset.py) 自动联结 GCAT、UCS、WMO OSCAR、eoPortal 与 FCC 申报生成，每代星座仅保留 1 颗，未独立核验的字段（含 GCAT `DryMass == Mass` 占位值）统一标 `null`。 |
| [`datasets/mdo_stress_cases.json`](datasets/mdo_stress_cases.json) | **8 项工况** | 5 项可行多学科压力算例 + **3 项物理不可行陷阱**（25 kg SAR+返回舱、5 万美元 SAR、260 km 10 年 VLEO）。 |
| [`datasets/agent_tasks.json`](datasets/agent_tasks.json) | **16 项任务** | 缺参澄清（4 项，中英双语）、多约束修复（4 项）、多方案权衡（4 项）、抗幻觉与 Phase 0/A 边界诚实性（4 项）。 |

### `v0.2.0` 扩充版 L2 留出盲测分项诊断（77 颗真星，`≤2021` dev vs `2022–2026` held_out）

| 留出切片（`2022–2026` 未见真星） | 样本数 | SatDesign Studio MAPE（偏差 / ±20% 覆盖） | SMAD 教材基线 MAPE（偏差 / ±20% 覆盖） |
| :--- | :---: | :---: | :---: |
| **`held_out_microsat_30_250kg`（主评测档）** | **26** | **`45.05%`**（`-0.3%` / `23.1%`） | `48.80%`（`-11.2%` / `19.2%`） |
| `held_out_microsat_eo_optical`（光学微纳） | 12 | **`52.14%`**（`-4.9%` / `8.3%`） | `59.98%`（`-2.7%` / `8.3%`） |
| `held_out_microsat_sar`（商业 SAR 微纳） | 8 | **`41.57%`**（`-10.2%` / `25.0%`） | `42.55%`（`-13.7%` / `37.5%`） |
| `held_out_microsat_comms`（通信微纳） | 6 | `35.51%`（`+22.0%` / **`50.0%`**） | **`34.78%`**（`-24.8%` / `16.7%`） |
| `held_out_smallsat_250_500kg` _（v1.5 多吨位）_ | 10 | **`11.98%`**（`+1.6%` / **`80.0%`**） | `74.55%`（`-74.5%` / `0.0%`） |
| `held_out_cubesat_lt20kg` _（v1.5 多吨位）_ | 8 | **`47.37%`**（`+29.7%` / **`12.5%`**） | `107.31%`（`+102.2%` / `0.0%`） |
| **`held_out_all_scales`（`2022–2026` 全量级）** | **44** | **`37.96%`**（`R² = 0.803` / **`34.1%`**） | `65.29%`（`R² = -0.243` / `11.4%`） |

> **闭环演进效果**：77 颗真星盲测直接驱动了 SatDesign Studio v1.5 跨吨位货架单机目录（69 款真实在轨单机）与高热流 OSR 散热面升级——**L3 压测与陷阱拦截达到 `100.0%`（`8/8`）**，44 颗全量级未见真星 MAPE 从 `306.0%` 降至 **`37.96%`（`R² = 0.803`）**，总分反超 SMAD 基线位列 L1–L3 榜首（`70.0` vs `67.5`）。

> 可一键从官方库重新构建数据：`python3 scripts/build_flight_dataset.py --download --cache-dir ./raw_cache`。

---

## 🏛️ 四层评分协议与架构

```mermaid
flowchart TB
    subgraph Adapters["即插即用适配器层（零硬代码耦合）"]
        A1["baseline_smad<br/>内置 SMAD 基线"]
        A2["satdesign_http / local<br/>SatDesign Studio"]
        A3["pure_llm<br/>纯大模型无工具"]
        A4["openai_agent<br/>任意 LLM + 校验器"]
        A5["自定义 Adapter<br/>OpenMDAO / CDF 等"]
    end

    Adapters --> S["厂商中立统一协议<br/>MissionSpec -> DesignOutput / AgentTurnOutput"]

    S --> L1["L1 物理 V&V（6 项）<br/>Score = 100 × Passed / 6"]
    S --> L2["L2 真星盲测（77 颗）<br/>Score = max(0, 100 − 2 × HeldOut_Microsat_MAPE)"]
    S --> L3["L3 MDO & 陷阱（8 项）<br/>Score = 100 × (Feasible_Pass + Traps_Caught) / 8"]
    S --> L4["L4 Agent 协同（16 项）<br/>Score = 100 × Passed / 16（硬物理门禁 + ≤1.5% 数值对齐）"]

    L1 & L2 & L3 & L4 --> R["JSON 评测报告 + Markdown 评分卡 + 横向排行榜"]
```

---

## 🚀 60 秒快速上手

零第三方包依赖（仅需 **Python 3.10+** 标准库）：

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. 运行全套自测（5/5，含 Mock OpenAI HTTP 工具调用 L4 集成测试）
python3 -m unittest discover -s tests -v

# 2. 不依赖任何外部软件，直接跑内置 SMAD 教材基线
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

### 复现完整受控 A/B 实验（纯大模型 vs 大模型+Studio vs SMAD）

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.deepseek.com/v1"

python3 scripts/run_ab_experiment.py \
  --studio-path /path/to/dsh-satdesign-studio \
  --out-dir results/
```

---

## 🌐 Astroup Lab（向上跃升）开源生态

欢迎浏览我们在 **AI 航天器总体设计、太空具身智能与在轨操控** 方向的完整开源矩阵（[astroup.com](https://astroup.com)）：

| 项目 | 方向 | 核心亮点与论文 | Stars |
| :--- | :--- | :--- | :---: |
| **[SatDesign-Bench](https://github.com/AstroUpLab/satdesign-bench)** *(当前仓库)* | AI4S 航天器设计评测 | 覆盖 77 颗真实在轨卫星的开源 4 层（`L1–L4`）航天器总体设计与 AI4S 智能体评测基准 | [![Stars](https://img.shields.io/github/stars/AstroUpLab/satdesign-bench?style=flat-square)](https://github.com/AstroUpLab/satdesign-bench) |
| **[SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | 小卫星总体概念设计 | 零第三方依赖 Python + 60 FPS WebGL Phase 0/A 卫星设计工作台与 `dsh` 插件（MDO、16×16 热控 CAE、8K 地球、STEP/STL） | [![Stars](https://img.shields.io/github/stars/AstroUpLab/dsh-satdesign-studio?style=flat-square)](https://github.com/AstroUpLab/dsh-satdesign-studio) |
| **[CoMo-WM](https://github.com/AstroUpLab/CoMo-WM)** | 动量守恒世界模型与操控 | $SE(3)\times\mathfrak{se}(3)^*$ 守恒结构混合世界模型、无标签 IC-CLS 惯量辨识与 $>1\,\text{kHz}$ `CoMo-GJM` 控制器（[arXiv:2612.14830](https://arxiv.org/abs/2612.14830)） | [![Stars](https://img.shields.io/github/stars/AstroUpLab/CoMo-WM?style=flat-square)](https://github.com/AstroUpLab/CoMo-WM) |
| **[AstroBench](https://github.com/AstroUpLab/AstroBench)** | 空间操作基准 | 失重自由漂浮捕获与舱内操作基准（8,414 个物体、5 大舱段、MELFI & RRM 工位；[arXiv:2610.31064](https://arxiv.org/abs/2610.31064)） | [![Stars](https://img.shields.io/github/stars/AstroUpLab/AstroBench?style=flat-square)](https://github.com/AstroUpLab/AstroBench) |

---

## 📖 引用与开源协议

```bibtex
@software{wang2026satdesignbench,
  title   = {SatDesign-Bench: An Open, Vendor-Neutral 4-Tier Benchmark Suite for Spacecraft Conceptual Design and AI4S Co-Design Agents},
  author  = {Zizhe Wang},
  year    = {2026},
  url     = {https://github.com/AstroUpLab/satdesign-bench},
  license = {Apache-2.0}
}
```

<a href="https://star-history.com/#AstroUpLab/satdesign-bench&Date">
  <img src="https://api.star-history.com/svg?repos=AstroUpLab/satdesign-bench&type=Date" alt="Star History Chart" width="680" />
</a>

采用 **Apache License 2.0** 协议（[LICENSE](LICENSE)）。欢迎通过 [CONTRIBUTING.md](CONTRIBUTING.md) 提交新星数据、自定义求解器适配器或最新大模型 L4 榜单成绩。
