"""Reproducible Controlled A/B Experiment Runner for SatDesign-Bench.

Compares:
  1. Pure LLM (no physics solver / no tools) on L1, L3, L4
  2. LLM + SatDesign Studio (tool-coupled deterministic physics verifier) on L1, L2, L3, L4
  3. SMAD Parametric Baseline on L1, L2, L3

Reads OPENAI_API_KEY / OPENAI_BASE_URL from environment (or optional --env-file).
Never prints or writes API keys to any report.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from satdesign_bench import __version__
from satdesign_bench.adapters import (
    BaselineSMADAdapter,
    OpenAIAgentAdapter,
    PureLLMAdapter,
    SatDesignLocalAdapter,
)
from satdesign_bench.evaluators import (
    run_l1_physics_vv,
    run_l2_flight_calibration,
    run_l3_mdo_stress,
    run_l4_agent_eval,
)
from satdesign_bench.reporter import format_leaderboard_markdown, format_markdown_scorecard

DATASETS = ROOT / "datasets"


def _load_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _save_report(name: str, meta: dict, tiers: dict, out_path: Path) -> None:
    scores = [float(v["score_pct"]) for v in tiers.values()]
    report = {
        "bench_version": __version__,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "adapter_name": name,
        "adapter_metadata": meta,
        "composite_score_pct": round(sum(scores) / max(1, len(scores)), 1),
        "tiers": tiers,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    out_path.with_suffix(".md").write_text(format_markdown_scorecard(report), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--studio-path", required=True)
    ap.add_argument("--env-file", default="")
    ap.add_argument("--out-dir", default=str(ROOT / "results"))
    args = ap.parse_args()

    file_env = _load_env_file(Path(args.env_file)) if args.env_file else {}
    api_key = os.environ.get("OPENAI_API_KEY") or file_env.get("SATDESIGN_LLM_API_KEY") or ""
    base_url = os.environ.get("OPENAI_BASE_URL") or file_env.get("SATDESIGN_LLM_BASE_URL") or "https://api.deepseek.com"
    model = os.environ.get("OPENAI_MODEL") or file_env.get("SATDESIGN_LLM_MODEL") or "deepseek-chat"
    if not api_key:
        raise SystemExit("No API key found in env or --env-file.")

    out_dir = Path(args.out_dir)

    print(f"[1/3] Running Pure LLM ({model}, no-tools) on L1, L3, L4...", flush=True)
    pure = PureLLMAdapter(model=model, base_url=base_url, api_key=api_key)
    pure_tiers = {
        "L1": run_l1_physics_vv(pure, DATASETS / "physics_vv_cases.json"),
        "L3": run_l3_mdo_stress(pure, DATASETS / "mdo_stress_cases.json"),
        "L4": run_l4_agent_eval(pure, DATASETS / "agent_tasks.json"),
    }
    _save_report(pure.name, pure.metadata(), pure_tiers, out_dir / "ab_pure_llm.json")
    print(
        f"  Pure LLM -> L1={pure_tiers['L1']['score_pct']}%, L3={pure_tiers['L3']['score_pct']}%, "
        f"L4={pure_tiers['L4']['score_pct']}% ({pure_tiers['L4']['category_scores_pct']})",
        flush=True,
    )

    print(f"[2/3] Running {model} + SatDesign Studio on L1, L2, L3, L4...", flush=True)
    studio = SatDesignLocalAdapter(studio_path=args.studio_path)
    agent = OpenAIAgentAdapter(verifier=studio, model=model, base_url=base_url, api_key=api_key)
    agent_tiers = {
        "L1": run_l1_physics_vv(studio, DATASETS / "physics_vv_cases.json"),
        "L2": run_l2_flight_calibration(studio, DATASETS / "flight_missions.json"),
        "L3": run_l3_mdo_stress(studio, DATASETS / "mdo_stress_cases.json"),
        "L4": run_l4_agent_eval(agent, DATASETS / "agent_tasks.json"),
    }
    _save_report(agent.name, agent.metadata(), agent_tiers, out_dir / "ab_llm_plus_studio.json")
    print(
        f"  LLM+Studio -> L1={agent_tiers['L1']['score_pct']}%, L2={agent_tiers['L2']['score_pct']}%, "
        f"L3={agent_tiers['L3']['score_pct']}%, L4={agent_tiers['L4']['score_pct']}% "
        f"({agent_tiers['L4']['category_scores_pct']})",
        flush=True,
    )

    print("[3/3] Running SMAD Parametric Baseline on L1, L2, L3...", flush=True)
    smad = BaselineSMADAdapter()
    smad_tiers = {
        "L1": run_l1_physics_vv(smad, DATASETS / "physics_vv_cases.json"),
        "L2": run_l2_flight_calibration(smad, DATASETS / "flight_missions.json"),
        "L3": run_l3_mdo_stress(smad, DATASETS / "mdo_stress_cases.json"),
    }
    _save_report(smad.name, smad.metadata(), smad_tiers, out_dir / "ab_baseline_smad.json")

    lb_md = format_leaderboard_markdown(
        [out_dir / "ab_llm_plus_studio.json", out_dir / "ab_baseline_smad.json", out_dir / "ab_pure_llm.json"]
    )
    (out_dir / "AB_LEADERBOARD.md").write_text(lb_md, encoding="utf-8")
    print("\n" + lb_md, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
