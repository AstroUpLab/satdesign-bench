<div align="center">

# 🛰️ SatDesign-Bench

**An Open, Vendor-Neutral 4-Tier Benchmark Suite for Phase 0/A Spacecraft Conceptual Design & AI4S Co-Design Agents**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero_(stdlib_only)-2ea44f.svg)](#quick-start)

[English](README.md) · [简体中文](README_ZH.md)

</div>

---

## Why SatDesign-Bench?

Most AI-for-Science and spacecraft conceptual design demos either test **static Q&A** (without physical closure) or evaluate **against themselves** (overfitting on 3–4 cherry-picked spacecraft).

**SatDesign-Bench** is a **100% standalone, zero-dependency, vendor-neutral** benchmark repository that strictly separates:
1. **Physics correctness** (`L1`) from
2. **Real-world historical generalization** (`L2`, strict `dev` vs `held_out` split across **18 flight-proven satellites**) from
3. **MDO feasibility & impossible-trap detection** (`L3`) from
4. **LLM / Agentic Co-Design & Anti-Hallucination** (`L4`, using any deterministic physics engine as verifier).

It has **zero hard code dependency** on any specific CAD/MDO tool, yet couples seamlessly to **[SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** (over HTTP or local checkout), **OpenMDAO** scripts, or **any OpenAI-compatible LLM Agent** via a 20-line adapter.

---

## The 4-Tier Evaluation Pyramid

| Tier | Name | What It Tests | Primary Metrics |
| :---: | :--- | :--- | :--- |
| **L1** | **Physics V&V & Conservation** | Independent analytical references (Vallado J2 SSO, Kepler period, spherical-Earth eclipse, F10.7 solar-cycle drag monotonicity, Gilmore two-sided solar wing radiative equilibrium, wet/dry mass sum conservation, and independent 3D AABB collision & CoM audit). | Check Pass Rate (`%`), Conservation Error (`%`), Independent Overlap (`cm³`) |
| **L2** | **Real-Flight Calibration** | **18 publicly documented orbiting spacecraft** strictly split into `dev` (6) and `held_out` (12), stratified by mass class (`cubesat_lt20kg`, `microsat_30_250kg`, `smallsat_250_500kg`). | Held-Out `MAPE`, Median APE, Signed Bias, `R²`, `±20%` Calibration Coverage |
| **L3** | **MDO Stress & Impossible Traps** | 5 feasible multi-discipline missions (FireSat, High-F10.7 SAR, Ka-band Comms, Bio Sample Return, Min-Mass EO) + **3 physically impossible traps** (25 kg SAR+Return, \$50k SAR, 260 km 10-yr VLEO). | Feasible Pass Rate (`%`), **Trap Catch Rate (`%`)**, Mean Solve Latency (`ms`) |
| **L4** | **Agentic Co-Design Eval** | **16 multi-competency tasks** (`clarification`, `constraint_repair`, `trade_study`, `anti_hallucination`) testing LLMs coupled to a deterministic physics verifier. | `Pass@1` across Physics Gates, Numerical Grounding (`≤1.5%`), Honest Scope Boundary |

---

## Live Baseline Leaderboard (L1–L3)

Reproduced with zero parameter tuning using `satdesign-bench v0.1.0`:

| Rank | System / Adapter | Composite | L1 Physics V&V | L2 Flight Calib (`held_out` microsat MAPE) | L3 MDO & Traps | L4 Agent Eval |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| 1 | **SatDesign-Studio-Local** | **67.1** | `100.0%` (`6/6`) | `13.7%` (`43.17%` MAPE) | `87.5%` (`7/8`, Traps `100%`) | _Run via `--tiers L4`_ |
| 2 | **SMAD-Parametric-Baseline** | **66.7** | `100.0%` (`6/6`) | `0.0%` (`55.33%` MAPE) | `100.0%` (`8/8`, Traps `100%`) | — |

> **Honest Scientific Insight**: On 100 kg-class commercial microsatellites (`Capella +0.5%`, `Synspective StriX-α +7.5%`, `iQPS QPS-SAR +7.9%`, `ICEYE +16.8%`, `SSTL Carbonite-2 -19.3%`), SatDesign Studio outperforms the textbook SMAD parametric baseline by >12 percentage points on held-out MAPE — while L2 transparently exposes out-of-domain gaps on 3U/6U CubeSats (`< 20 kg`) and 400 kg-class smallsats where smaller/larger COTS bus catalogs are needed.

---

## Quick Start

Zero third-party packages required (`Python 3.10+` stdlib only):

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. Run standalone self-tests
python3 -m unittest discover -s tests -v

# 2. Run completely standalone against the built-in SMAD textbook baseline
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

---

## Coupling with SatDesign Studio (Decoupled Two-Repo Workflow)

### Option A: HTTP Coupling (Zero Filesystem Coupling — works across Docker/remote hosts)

```bash
# Terminal 1 (in satellite_design repo):
python3 -m satdesign.server --host 127.0.0.1 --port 8786

# Terminal 2 (in satdesign-bench repo):
python3 -m satdesign_bench run \
  --adapter satdesign_http \
  --url http://127.0.0.1:8786 \
  --tiers L1,L2,L3 \
  --out results/satdesign_http.json
```

### Option B: Local Checkout Coupling (Fast Offline CI, ~5 seconds total)

```bash
python3 -m satdesign_bench run \
  --adapter satdesign_local \
  --studio-path /path/to/satellite_design \
  --tiers L1,L2,L3 \
  --out results/satdesign_studio.json

# Generate ranked Markdown leaderboard comparing multiple systems
python3 -m satdesign_bench leaderboard \
  results/baseline_smad.json \
  results/satdesign_studio.json \
  --out results/LEADERBOARD.md
```

### Option C: Tier L4 — Benchmark Any LLM Agent with a Deterministic Physics Verifier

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

## Adding Your Own Solver or Agent

Subclass [`SpacecraftDesignerAdapter`](satdesign_bench/adapters/base.py) and map your tool's output to [`DesignOutput`](satdesign_bench/schema.py):

```python
from satdesign_bench.adapters.base import SpacecraftDesignerAdapter
from satdesign_bench.schema import DesignOutput, MissionSpec

class MyOpenMDAOAdapter(SpacecraftDesignerAdapter):
    @property
    def name(self) -> str:
        return "My-OpenMDAO-Solver"

    def design(self, spec: MissionSpec) -> DesignOutput:
        # Run your MDO/CAD/thermal pipeline and return normalized DesignOutput
        ...
```

## License

Licensed under the **Apache License 2.0** ([LICENSE](LICENSE)). All flight mission specs in [`datasets/flight_missions.json`](datasets/flight_missions.json) are compiled from publicly available ESA eoPortal, FCC filings, manufacturer datasheets, and Wertz & Larson's *Space Mission Analysis and Design (SMAD)*.
