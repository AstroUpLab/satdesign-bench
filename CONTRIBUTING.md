# Contributing to SatDesign-Bench

SatDesign-Bench is an open, vendor-neutral benchmark suite. Contributions are welcome in three main areas:

## 1. Submit a New Spacecraft Mission (`datasets/flight_missions.json`)
- Include a verifiable primary public source (ESA eoPortal, NASA, FCC filing, peer-reviewed paper, or manufacturer datasheet).
- Set unavailable metrics explicitly to `null` — never estimate or fabricate ground truth.
- New submissions go into the `held_out` split by default to prevent overfitting.

## 2. Add a New Solver / Agent Adapter (`satdesign_bench/adapters/`)
- Subclass `SpacecraftDesignerAdapter` in `satdesign_bench/adapters/base.py`.
- Keep hard dependencies optional via lazy imports inside `__init__`.

## 3. Submit a Leaderboard Entry
1. Run `python3 -m satdesign_bench run --adapter <your_adapter> --tiers L1,L2,L3,L4 --out results/<run>.json`.
2. Ensure all tests pass: `python3 -m unittest discover -s tests -v`.
3. Open a PR with the JSON report and reproduction command.
