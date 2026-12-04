<div align="center">

# 🛰️ SatDesign-Bench

**An Open, Vendor-Neutral 4-Tier Benchmark Suite for Phase 0/A Spacecraft Conceptual Design & AI4S Co-Design Agents**

[![CI](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero_(stdlib_only)-2ea44f.svg)](#quick-start)
[![Companion Studio](https://img.shields.io/badge/Companion-SatDesign_Studio-7c3aed.svg)](https://github.com/AstroUpLab/dsh-satdesign-studio)

[English](README.md) · [简体中文](README_ZH.md) · [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio) · [Contributing](CONTRIBUTING.md)

[Live Leaderboard](#-live-controlled-ab-leaderboard-l1l4) · [4-Tier Architecture](#-the-4-tier-evaluation-pyramid) · [Quick Start](#-quick-start) · [Coupling Guide](#-coupling-with-satdesign-studio-or-your-own-solver) · [Add an Adapter](#-adding-your-own-solver-or-agent)

</div>

---

## 💡 Why SatDesign-Bench?

Existing AI4S aerospace benchmarks test **static textbook Q&A** (no physical closure), while most conceptual CAD/MDO tools evaluate **only against themselves** on 3–4 cherry-picked satellites.

**SatDesign-Bench** is a **100% standalone, zero-dependency, vendor-neutral** benchmark suite that strictly decouples four independent scientific questions:
1. **Does the physics obey conservation laws & handbook equations?** (`L1`)
2. **Does it generalize to unseen real orbiting spacecraft?** (`L2`, strict `dev` vs `held_out` split across **18 flight-proven satellites**)
3. **Can it close hard MDO stress cases and reject physically impossible traps?** (`L3`)
4. **Can an LLM / Agent actually co-design verified spacecraft without hallucinating?** (`L4`, 16 multi-competency tasks scored by a deterministic physics verifier)

---

## 🏆 Live Controlled A/B Leaderboard (L1–L4)

Reproduced with zero parameter tuning using `satdesign-bench v0.1.0` (`deepseek-chat`, `temperature=0.1`):

| Rank | System / Adapter | Tiers | L1 Physics V&V (`6` checks) | L2 Held-Out Microsat Calib (`8` unseen real sats) | L3 MDO & Traps (`8` cases) | L4 Agent Co-Design (`16` tasks) | L4 Breakdown (`Clr / Rep / Trd / Hal`) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`deepseek-chat` + [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | `4/4` | **`100.0%`** (`6/6`) | **`43.17%` MAPE** *(score `13.7`)* | **`87.5%`** *(Traps `100%`, `0.0 cm³` overlap)* | **`100.0%`** (`16/16`) | `100% / 100% / 100% / 100%` |
| **2** | **SMAD-Parametric-Baseline** *(built-in)* | `3/4` | `100.0%` (`6/6`) | `55.33%` MAPE *(score `0.0`)* | `100.0%` *(parametric only)* | — | — |
| **3** | **Pure `deepseek-chat`** *(no tools / no solver)* | `3/4` | `83.3%` (`5/6`) | — | `100.0%`* *(self-reported, `0` 3D boxes)* | **`43.8%`** (`7/16`) | `100% / 0% / 0% / 75%` |

> **Key Empirical Finding — Why Pure LLMs Need Deterministic Physics Coupling**:
> 1. **Solar-Cycle & Eclipse Blindness (`L1`)**: Pure `deepseek-chat` output the identical static `285.0 m/s` delta-V across low/moderate/high F10.7 solar activity (`1.00×` ratio) and hardcoded `0.36` eclipse even on a 06:00 Dawn-Dusk SSO.
> 2. ***"Cap-Hugging" Mass Hallucination (`L3`)*:** On all 5 feasible missions with caps of `180 / 220 / 200 / 220 / 130 kg`, Pure `deepseek-chat` mechanically returned `178.5 / 218.5 / 198.5 / 218.0 / 128.5 kg` (`cap − 1.5 kg`) with `0` placed components and self-stamped `"thermal_passed": true`.
> 3. **Verified Engineering Closure (`L4`, `+56.2 pts`)**: Coupling `deepseek-chat` to **SatDesign Studio** lifted L4 verified Pass@1 from `43.8%` to **`100.0%`**, including 3-turn autonomous thermal repair on `AGT-REP-02` (`108.76 kg`, all 6 gates PASS).

---

## 🏛️ The 4-Tier Evaluation Pyramid

```mermaid
flowchart TB
    subgraph Adapters["Pluggable Adapters (Zero Hard Dependency)"]
        A1["baseline_smad<br/>(Built-in SMAD)"]
        A2["satdesign_http / local<br/>(SatDesign Studio)"]
        A3["pure_llm<br/>(Raw LLM, No Tools)"]
        A4["openai_agent<br/>(Any LLM + Verifier)"]
        A5["Custom Adapter<br/>(OpenMDAO / CDF / etc.)"]
    end

    Adapters --> S["Vendor-Neutral Schema<br/>MissionSpec -> DesignOutput / AgentTurnOutput"]

    S --> L1["L1 Physics V&V (6 checks)<br/>Vallado J2 · F10.7 Drag · Gilmore SA · Mass & 3D AABB"]
    S --> L2["L2 Flight Calibration (18 real sats)<br/>6 dev + 12 held_out · Stratified MAPE, R², ±20% Cov"]
    S --> L3["L3 MDO & Traps (8 scenarios)<br/>5 Feasible Stress + 3 Physically-Impossible Traps"]
    S --> L4["L4 Agent Co-Design (16 tasks)<br/>Clarification · Repair · Trade Study · Anti-Hallucination"]

    L1 & L2 & L3 & L4 --> R["Scorecard (.json / .md) & Multi-System Leaderboard"]
```

---

## 🚀 Quick Start

Zero third-party packages required (**Python 3.10+** stdlib only):

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. Run self-tests (includes mock OpenAI HTTP tool-calling integration test)
python3 -m unittest discover -s tests -v

# 2. Run completely standalone against the built-in SMAD textbook baseline
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

---

## 🔗 Coupling with SatDesign Studio (or Your Own Solver)

### 1. HTTP Coupling (Zero Filesystem Coupling — works across Docker / remote hosts)

```bash
# Terminal 1 (SatDesign Studio):
python3 -m satdesign.server --host 127.0.0.1 --port 8786

# Terminal 2 (SatDesign-Bench):
python3 -m satdesign_bench run \
  --adapter satdesign_http \
  --url http://127.0.0.1:8786 \
  --tiers L1,L2,L3 \
  --out results/satdesign_http.json
```

### 2. Local Checkout Coupling (Fast Offline CI, ~5 seconds total)

```bash
python3 -m satdesign_bench run \
  --adapter satdesign_local \
  --studio-path /path/to/dsh-satdesign-studio \
  --tiers L1,L2,L3 \
  --out results/satdesign_studio.json
```

### 3. Reproduce the Full Controlled A/B Experiment (Pure LLM vs `LLM + Studio` vs SMAD)

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.deepseek.com/v1"

python3 scripts/run_ab_experiment.py \
  --studio-path /path/to/dsh-satdesign-studio \
  --out-dir results/
```

### 4. Generate a Ranked Multi-System Leaderboard

```bash
python3 -m satdesign_bench leaderboard \
  results/ab_llm_plus_studio.json \
  results/ab_baseline_smad.json \
  results/ab_pure_llm.json \
  --out results/LEADERBOARD.md
```

---

## 🧩 Adding Your Own Solver or Agent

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

See [CONTRIBUTING.md](CONTRIBUTING.md) to submit new flight missions (`held_out`), custom adapters, or leaderboard entries.

---

## 📖 Citation

```bibtex
@software{astrouplab2026satdesignbench,
  title   = {SatDesign-Bench: An Open, Vendor-Neutral 4-Tier Benchmark Suite for Spacecraft Conceptual Design and AI4S Co-Design Agents},
  author  = {AstroUpLab},
  year    = {2026},
  url     = {https://github.com/AstroUpLab/satdesign-bench},
  license = {Apache-2.0}
}
```

## ⭐ Star History

<a href="https://star-history.com/#AstroUpLab/satdesign-bench&Date">
  <img src="https://api.star-history.com/svg?repos=AstroUpLab/satdesign-bench&type=Date" alt="Star History Chart" width="680" />
</a>

## 📜 License & Data Provenance

Licensed under the **Apache License 2.0** ([LICENSE](LICENSE)). All 18 flight spacecraft records in [`datasets/flight_missions.json`](datasets/flight_missions.json) are compiled from publicly available ESA eoPortal, FCC filings, manufacturer datasheets, and Wertz & Larson's *Space Mission Analysis and Design (SMAD)*.
