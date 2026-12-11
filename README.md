<div align="center">

<img src="docs/images/social_preview.jpg" alt="SatDesign-Bench — 4-Tier Spacecraft Conceptual Design & AI4S Agent Benchmark" width="100%" />

# 🛰️ SatDesign-Bench

**An Open, Vendor-Neutral 4-Tier Benchmark Suite for Phase 0/A Spacecraft Conceptual Design & AI4S Co-Design Agents**

[![CI](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/AstroUpLab/satdesign-bench/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero_(stdlib_only)-2ea44f.svg)](#60-second-quick-start)
[![Dataset](https://img.shields.io/badge/Dataset-77_Real_Sats_(v0.2)_%7C_16_Agent_Tasks-0ea5e9.svg)](#dataset-card--anti-leakage-protocol)
[![Companion Studio](https://img.shields.io/badge/Companion-SatDesign_Studio-7c3aed.svg)](https://github.com/AstroUpLab/dsh-satdesign-studio)

[English](README.md) · [简体中文](README_ZH.md) · [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio) · [Contributing](CONTRIBUTING.md)

[Why SatDesign-Bench?](#-why-satdesign-bench) · [Live A/B Leaderboard](#-live-controlled-ab-leaderboard-l1l4) · [Failure Case Studies](#-empirical-case-studies-why-pure-llms-fail-on-physics) · [Dataset Card](#-dataset-card--anti-leakage-protocol) · [Scoring Protocol](#-scoring-protocol--architecture) · [60s Quick Start](#-60-second-quick-start)

</div>

---

## 💡 Why SatDesign-Bench?

Evaluating AI-for-Science and spacecraft conceptual design tools currently suffers from two blind spots:
- **Existing AI aerospace benchmarks** (e.g. textbook QA suites) test **static text recall** — never checking whether a proposed spacecraft actually closes orbital mechanics, thermal balance, 24h battery SOC, logical ICD buses, or collision-free 3D packaging.
- **Conceptual MDO / CAD tools** rarely publish standardized blind benchmarks across unseen flight-proven satellites, making cross-system comparisons impossible.

**SatDesign-Bench** solves both in a **100% standalone, zero-dependency, vendor-neutral** benchmark suite with its own independent aerospace handbook verifiers (`physics_ref.py`) — strictly separating:
1. **Physics V&V & Conservation (`L1`)** — Does the solver obey analytical orbital mechanics, F10.7 drag scaling, radiative equilibrium, mass conservation, and independent 3D AABB collision checks?
2. **Real-Flight Generalization (`L2`)** — How accurate is it on **77 publicly documented orbiting satellites** (GCAT + UCS + WMO OSCAR + eoPortal/FCC, 2001–2026) strictly partitioned by launch year into `dev` (33, `≤2021`) and `held_out` (44, `2022–2026`, zero tuning)?
3. **MDO Stress & Physically-Impossible Traps (`L3`)** — Can it close tough coupled missions *and* honestly reject impossible specifications instead of hallucinating a pass?
4. **Agentic Co-Design & Anti-Hallucination (`L4`)** — Can an LLM + Verifier actually clarify ambiguous requirements, autonomously repair broken constraints, run multi-variant trade studies, and ground every reported number within `1.5%`?

---

## 📊 Visual Results & Live Controlled A/B Leaderboard (L1–L4)

<p align="center">
  <img src="docs/images/ab_benchmark_chart.svg" alt="SatDesign-Bench Controlled A/B Results Chart" width="100%" />
</p>

All numbers below are unedited live outputs from `satdesign-bench v0.1.0` (`deepseek-chat`, `temperature=0.1`, zero parameter tuning):

| Rank | System / Adapter | Tiers | L1 Physics V&V (`6` checks) | L2 Held-Out Microsat Calib (`8` unseen real sats) | L3 MDO & Traps (`8` cases) | L4 Agent Co-Design (`16` tasks) | L4 Breakdown (`Clr / Rep / Trd / Hal`) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`deepseek-chat` + [SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | `4/4` | **`100.0%`** (`6/6`) | **`43.17%` MAPE** *(vs SMAD `55.33%`)* | **`87.5%`** *(Traps `100%`, `0.0 cm³` overlap)* | **`100.0%`** (`16/16`) | `100% / 100% / 100% / 100%` |
| **2** | **SMAD-Parametric-Baseline** *(built-in)* | `3/4` | `100.0%` (`6/6`) | `55.33%` MAPE | `100.0%` *(parametric only)* | — | — |
| **3** | **Pure `deepseek-chat`** *(no tools / no solver)* | `3/4` | `83.3%` (`5/6`) | — | `100.0%`* *(self-reported, `0` 3D boxes)* | **`43.8%`** (`7/16`) | `100% / 0% / 0% / 75%` |

---

## 🔬 Empirical Case Studies: Why Pure LLMs Fail on Physics

Running `scripts/run_ab_experiment.py` uncovered **3 concrete, reproducible failure modes** when prompting an LLM directly without a deterministic physics engine:

### 1. "Cap-Hugging" Mass Hallucination (`L3`)
Instead of computing subsystem mass closure, Pure `deepseek-chat` systematically returned **`max_wet_mass_kg − 1.5 kg`** across every distinct mission class and self-stamped `"thermal_passed": true, "icd_passed": true` with **`0` placed 3D units**:

| L3 Stress Mission | Mass Cap | Pure `deepseek-chat` (No Solver) | SatDesign Studio (Real COTS BOM + 3D) |
| :--- | :---: | :---: | :---: |
| `MDO-FIRESAT-STD` (700 km EO + AI) | `180.0 kg` | `178.5 kg` *(cap − 1.5 kg, 0 3D boxes)* | **`80.8 kg`** *(real BOM, 0.0 cm³ overlap)* |
| `MDO-SAR-HIGH-SOLAR` (520 km SAR, high F10.7) | `220.0 kg` | `218.5 kg` *(cap − 1.5 kg, 0 3D boxes)* | **`108.8 kg`** *(honestly flags thermal stress)* |
| `MDO-COMMS-KA` (550 km Ka Broadband) | `200.0 kg` | `198.5 kg` *(cap − 1.5 kg, 0 3D boxes)* | **`100.3 kg`** *(ITU-R P.618 Ka 6.8 dB fade)* |
| `MDO-SAMPLE-RETURN` (Bio Return Capsule) | `220.0 kg` | `218.0 kg` *(cap − 2.0 kg, 0 3D boxes)* | **`79.8 kg`** *(RK4 ballistic re-entry)* |
| `MDO-MIN-MASS-GOAL` (Tight EO) | `130.0 kg` | `128.5 kg` *(cap − 1.5 kg, 0 3D boxes)* | **`45.9 kg`** *(min-mass COTS selection)* |

### 2. Solar-Cycle & Dawn-Dusk Eclipse Blindness (`L1`)
- **`VV-DRAG-F107` (450 km SSO, 5 yr)**: Pure `deepseek-chat` predicted an identical **`285.0 m/s`** for Low, Moderate, and High solar activity (`1.00×` ratio). **SatDesign Studio** solved MSIS-00 exponential drag scaling: **`142.5 → 306.2 → 721.2 m/s` (`5.06×`)**.
- **`VV-ORB-SSO700` (06:00 Dawn-Dusk SSO)**: Pure `deepseek-chat` hardcoded **`0.36` eclipse fraction** across all three orbits, ignoring Dawn-Dusk sun-synchronous geometry.

### 3. Autonomous Multi-Turn Constraint Repair (`L4`: `43.8%` → `100.0%`)
- On `AGT-REP-02` (520 km SAR under high solar activity, `< 150 kg`), Pure `deepseek-chat` produced unverified prose (`0%` repair pass). Coupled to **SatDesign Studio**, `deepseek-chat` autonomously ran **3 solver iterations** to close mass, cost, thermal, structural modal, 24h SOC, and logical ICD gates (`108.76 kg`, all 6 gates PASS).

---

## 📦 Dataset Card & Anti-Leakage Protocol

| Dataset File | Records | Partitioning & Provenance |
| :--- | :---: | :--- |
| [`datasets/physics_vv_cases.json`](datasets/physics_vv_cases.json) | **6 checks** | Analytical references from Vallado (4th ed.), Wertz *New SMAD*, Gilmore (2nd ed.), ECSS-E-HB-31-01, ITU-R P.618. |
| [`datasets/flight_missions.json`](datasets/flight_missions.json) | **77 spacecraft (`v0.2.0`)** | Strict **temporal split**: `dev` (`33`, launch `≤2021`) vs `held_out` (`44`, launch `2022–2026`) across 3 mission domains (`eo_optical`: 39, `comms`: 21, `sar`: 17) and 3 mass classes (`cubesat_lt20kg`: 16, `microsat_30_250kg`: 46, `smallsat_250_500kg`: 15). Reproducibly built via [`scripts/build_flight_dataset.py`](scripts/build_flight_dataset.py) from GCAT (`satcat.tsv`/`psatcat.tsv`), UCS Satellite Database, WMO OSCAR/Space REST API, ESA eoPortal, and FCC filings. Every spacecraft family appears at most once per generation; unverified fields (including GCAT placeholder `DryMass == Mass`) are explicitly `null`. |
| [`datasets/mdo_stress_cases.json`](datasets/mdo_stress_cases.json) | **8 scenarios** | 5 feasible multi-discipline missions + **3 physically impossible traps** (`25 kg SAR+Return`, `\$50k SAR`, `260 km 10-yr VLEO`). |
| [`datasets/agent_tasks.json`](datasets/agent_tasks.json) | **16 tasks** | 4 × `clarification` (CN+EN), 4 × `constraint_repair`, 4 × `trade_study`, 4 × `anti_hallucination` (refusal, exact numerical grounding, Phase 0/A scope boundary). |

### `v0.2.0` Expanded L2 Real-Flight Breakdown (`77` Real Satellites, Temporal Split `≤2021` vs `2022–2026`)

| Held-Out Slice (`2022–2026`) | Count | SatDesign Studio MAPE (Bias / ±20% Cov) | SMAD Baseline MAPE (Bias / ±20% Cov) |
| :--- | :---: | :---: | :---: |
| **`held_out_microsat_30_250kg` (Primary)** | **26** | **`45.05%`** (`-0.3%` / `23.1%`) | `48.80%` (`-11.2%` / `19.2%`) |
| `held_out_microsat_eo_optical` | 12 | **`52.14%`** (`-4.9%` / `8.3%`) | `59.98%` (`-2.7%` / `8.3%`) |
| `held_out_microsat_sar` | 8 | **`41.57%`** (`-10.2%` / `25.0%`) | `42.55%` (`-13.7%` / `37.5%`) |
| `held_out_microsat_comms` | 6 | `35.51%` (`+22.0%` / **`50.0%`**) | **`34.78%`** (`-24.8%` / `16.7%`) |
| `held_out_smallsat_250_500kg` *(multi-scale v1.5)* | 10 | **`11.98%`** (`+1.6%` / **`80.0%`**) | `74.55%` (`-74.5%` / `0.0%`) |
| `held_out_cubesat_lt20kg` *(multi-scale v1.5)* | 8 | **`47.37%`** (`+29.7%` / **`12.5%`**) | `107.31%` (`+102.2%` / `0.0%`) |
| **`held_out_all_scales` (`2022–2026` total)** | **44** | **`37.96%`** (`R² = 0.803` / **`34.1%`**) | `65.29%` (`R² = -0.243` / `11.4%`) |

> **Diagnostic takeaway**: Expanding L2 to **77 real spacecraft** directly guided SatDesign Studio v1.5's multi-scale COTS expansion (69 real flight components across 3U–12U CubeSats, microsats, and 300–500 kg smallsats) and WCH OSR radiator sizing — lifting **L3 MDO & Traps to `100.0%` (`8/8`)**, dropping `held_out_all_scales` MAPE from `306.0%` to **`37.96%` (`R² = 0.803`)**, and bringing SatDesign Studio to **`#1` (`70.0`)** on the L1–L3 leaderboard.

<details>
<summary><b>Rebuild the 77-Spacecraft Catalog from Official Sources</b></summary>

```bash
# Downloads fresh GCAT TSV, UCS Satellite Database, and WMO OSCAR/Space REST API
python3 scripts/build_flight_dataset.py --download --cache-dir ./raw_cache
```

</details>

---

## 🏛️ Scoring Protocol & Architecture

```mermaid
flowchart TB
    subgraph Adapters["Pluggable Adapters (Zero Hard Code Coupling)"]
        A1["baseline_smad<br/>Built-in SMAD"]
        A2["satdesign_http / local<br/>SatDesign Studio"]
        A3["pure_llm<br/>Raw LLM (No Tools)"]
        A4["openai_agent<br/>Any LLM + Verifier"]
        A5["Custom Adapter<br/>OpenMDAO / CDF / etc."]
    end

    Adapters --> S["Vendor-Neutral Contract<br/>MissionSpec -> DesignOutput / AgentTurnOutput"]

    S --> L1["L1 Physics V&V (6 checks)<br/>Score = 100 × Passed / 6"]
    S --> L2["L2 Flight Calibration (77 sats)<br/>Score = max(0, 100 − 2 × HeldOut_Microsat_MAPE)"]
    S --> L3["L3 MDO & Traps (8 cases)<br/>Score = 100 × (Feasible_Pass + Traps_Caught) / 8"]
    S --> L4["L4 Agent Co-Design (16 tasks)<br/>Score = 100 × Passed / 16 (Physics Gates + ≤1.5% Grounding)"]

    L1 & L2 & L3 & L4 --> R["JSON Report + Markdown Scorecard + Multi-System Leaderboard"]
```

- **Independent Geometry & Conservation Verifier** ([`physics_ref.py`](satdesign_bench/physics_ref.py)): Never trusts self-reported flags alone — independently verifies $m_{\text{wet}} = m_{\text{dry}} + m_{\text{prop}}$ (`≤ 1%`), $m_{\text{dry}} = \sum m_{\text{sub}} + m_{\text{margin}}$ (`≤ 1%`), and 3D AABB collision volume (`≤ 0.5 cm³`) directly from exported `PlacementBox` coordinates.
- **Anti-Leakage Rule**: Never tune empirical coefficients on `held_out` missions; report `held_out_microsat_30_250kg` and `held_out_all_scales` separately so cross-scale domain boundaries remain transparent.

---

## 🚀 60-Second Quick Start

Zero third-party packages required (**Python 3.10+** stdlib only):

```bash
git clone https://github.com/AstroUpLab/satdesign-bench.git
cd satdesign-bench

# 1. Run self-tests (5/5 tests, including mock OpenAI HTTP function-calling L4 test)
python3 -m unittest discover -s tests -v

# 2. Run completely standalone against the built-in SMAD textbook baseline
python3 -m satdesign_bench run \
  --adapter baseline_smad \
  --tiers L1,L2,L3 \
  --out results/baseline_smad.json
```

---

## 🔗 Coupling Modes (Studio, Any LLM, or Your Own Solver)

### 1. Couple to SatDesign Studio via HTTP (Zero Filesystem Coupling)
```bash
# Terminal 1 (in dsh-satdesign-studio):
python3 -m satdesign.server --host 127.0.0.1 --port 8786

# Terminal 2 (in satdesign-bench):
python3 -m satdesign_bench run \
  --adapter satdesign_http \
  --url http://127.0.0.1:8786 \
  --tiers L1,L2,L3 \
  --out results/satdesign_http.json
```

### 2. Couple to SatDesign Studio via Local Checkout (Fast Offline CI, ~5s)
```bash
python3 -m satdesign_bench run \
  --adapter satdesign_local \
  --studio-path /path/to/dsh-satdesign-studio \
  --tiers L1,L2,L3 \
  --out results/satdesign_studio.json
```

### 3. Reproduce the Full Controlled A/B Study (Pure LLM vs `LLM + Studio` vs SMAD)
```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.deepseek.com/v1"

python3 scripts/run_ab_experiment.py \
  --studio-path /path/to/dsh-satdesign-studio \
  --out-dir results/
```

### 4. Plug In Your Own Solver (OpenMDAO / ESA CDF / Custom Agent)
Subclass [`SpacecraftDesignerAdapter`](satdesign_bench/adapters/base.py) and return [`DesignOutput`](satdesign_bench/schema.py):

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

---

## 🗺️ Roadmap

- [x] **v0.1**: 4-tier framework (`L1–L4`), 18 flight spacecraft (`dev`/`held_out`), 16 L4 tasks, 5 adapters (`baseline_smad`, `satdesign_http`, `satdesign_local`, `pure_llm`, `openai_agent`), live A/B study
- [ ] **v0.2**: Multi-model L4 Leaderboard (`DeepSeek-V3/R1`, `Claude`, `GPT-4o/o3`, `Gemini`, `Qwen`) + optional CalculiX 3D shell modal cross-verification hook in L1
- [ ] **v0.3**: Expand `held_out` flight catalog to 30+ spacecraft including GEO/MEO and deep-space smallsats

---

## 🌐 Astroup Lab Open-Source Ecosystem

Explore our full suite of open-source projects for **AI-for-Spacecraft design, space embodied AI, and orbital manipulation** ([astroup.com](https://astroup.com)):

| Project | Domain | Highlights & Paper | Stars |
| :--- | :--- | :--- | :---: |
| **[SatDesign-Bench](https://github.com/AstroUpLab/satdesign-bench)** *(this repo)* | AI4S Spacecraft Benchmark | Open 4-tier (`L1–L4`) benchmark for spacecraft MDO & AI4S co-design agents across 77 real orbiting satellites | [![Stars](https://img.shields.io/github/stars/AstroUpLab/satdesign-bench?style=flat-square)](https://github.com/AstroUpLab/satdesign-bench) |
| **[SatDesign Studio](https://github.com/AstroUpLab/dsh-satdesign-studio)** | Spacecraft Conceptual Design | Zero-dependency Python + 60 FPS WebGL Phase 0/A smallsat workbench & `dsh` plugin (MDO, 16×16 thermal CAE, 8K Earth, STEP/STL) | [![Stars](https://img.shields.io/github/stars/AstroUpLab/dsh-satdesign-studio?style=flat-square)](https://github.com/AstroUpLab/dsh-satdesign-studio) |
| **[CoMo-WM](https://github.com/AstroUpLab/CoMo-WM)** | Orbital Manipulation & World Models | Conservation-structured $SE(3)\times\mathfrak{se}(3)^*$ hybrid world model, label-free IC-CLS & $>1\,\text{kHz}$ `CoMo-GJM` ([arXiv:2612.14830](https://arxiv.org/abs/2612.14830)) | [![Stars](https://img.shields.io/github/stars/AstroUpLab/CoMo-WM?style=flat-square)](https://github.com/AstroUpLab/CoMo-WM) |
| **[AstroBench](https://github.com/AstroUpLab/AstroBench)** | Space Manipulation Benchmark | Free-floating capture & ISS cabin manipulation benchmark (8,414 objects, 5 cabins, MELFI & RRM workcells; [arXiv:2610.31064](https://arxiv.org/abs/2610.31064)) | [![Stars](https://img.shields.io/github/stars/AstroUpLab/AstroBench?style=flat-square)](https://github.com/AstroUpLab/AstroBench) |

---

## 📖 Citation

```bibtex
@software{wang2026satdesignbench,
  title   = {SatDesign-Bench: An Open, Vendor-Neutral 4-Tier Benchmark Suite for Spacecraft Conceptual Design and AI4S Co-Design Agents},
  author  = {Zizhe Wang},
  year    = {2026},
  url     = {https://github.com/AstroUpLab/satdesign-bench},
  license = {Apache-2.0}
}
```

## ⭐ Star History

<a href="https://star-history.com/#AstroUpLab/satdesign-bench&Date">
  <img src="https://api.star-history.com/svg?repos=AstroUpLab/satdesign-bench&type=Date" alt="Star History Chart" width="680" />
</a>

## 📜 License & Contributing

Licensed under the **Apache License 2.0** ([LICENSE](LICENSE)). Submit new `held_out` spacecraft missions, custom adapters, or leaderboard PRs via [CONTRIBUTING.md](CONTRIBUTING.md).
