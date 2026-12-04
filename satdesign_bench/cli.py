"""Command-Line Interface for SatDesign-Bench."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List

from . import __version__
from .adapters import (
    BaselineSMADAdapter,
    OpenAIAgentAdapter,
    PureLLMAdapter,
    SatDesignHTTPAdapter,
    SatDesignLocalAdapter,
    SpacecraftDesignerAdapter,
)
from .evaluators import (
    run_l1_physics_vv,
    run_l2_flight_calibration,
    run_l3_mdo_stress,
    run_l4_agent_eval,
)
from .reporter import format_leaderboard_markdown, format_markdown_scorecard

REPO_ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = REPO_ROOT / "datasets"


def _build_adapter(args: argparse.Namespace) -> SpacecraftDesignerAdapter:
    name = args.adapter.lower()
    if name == "baseline_smad":
        return BaselineSMADAdapter()
    if name == "pure_llm":
        return PureLLMAdapter(
            model=args.model,
            base_url=args.llm_base_url,
            api_key=args.api_key,
        )
    if name == "satdesign_http":
        return SatDesignHTTPAdapter(base_url=args.url)
    if name == "satdesign_local":
        if not args.studio_path:
            raise ValueError("--studio-path is required when --adapter satdesign_local is selected.")
        return SatDesignLocalAdapter(studio_path=args.studio_path)
    if name == "openai_agent":
        v_name = (args.verifier_adapter or "baseline_smad").lower()
        if v_name == "satdesign_local":
            verifier: SpacecraftDesignerAdapter = SatDesignLocalAdapter(studio_path=args.studio_path)
        elif v_name == "satdesign_http":
            verifier = SatDesignHTTPAdapter(base_url=args.url)
        else:
            verifier = BaselineSMADAdapter()
        return OpenAIAgentAdapter(
            verifier=verifier,
            model=args.model,
            base_url=args.llm_base_url,
            api_key=args.api_key,
        )
    raise ValueError(f"Unknown adapter: {args.adapter}")


def run_benchmark_cli(args: argparse.Namespace) -> Dict[str, Any]:
    adapter = _build_adapter(args)
    tiers_req = [t.strip().upper() for t in args.tiers.split(",") if t.strip()]
    tier_results: Dict[str, Any] = {}

    if "L1" in tiers_req:
        tier_results["L1"] = run_l1_physics_vv(adapter, DATASETS_DIR / "physics_vv_cases.json")
    if "L2" in tiers_req:
        tier_results["L2"] = run_l2_flight_calibration(adapter, DATASETS_DIR / "flight_missions.json")
    if "L3" in tiers_req:
        tier_results["L3"] = run_l3_mdo_stress(adapter, DATASETS_DIR / "mdo_stress_cases.json")
    if "L4" in tiers_req:
        tier_results["L4"] = run_l4_agent_eval(adapter, DATASETS_DIR / "agent_tasks.json")

    scores = [float(v["score_pct"]) for v in tier_results.values()]
    composite = round(sum(scores) / max(1, len(scores)), 1)

    report = {
        "bench_version": __version__,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "adapter_name": adapter.name,
        "adapter_metadata": adapter.metadata(),
        "composite_score_pct": composite,
        "tiers": tier_results,
    }

    md = format_markdown_scorecard(report)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path = out_path.with_suffix(".md")
        md_path.write_text(md, encoding="utf-8")
        print(f"Saved JSON report -> {out_path}")
        print(f"Saved Markdown scorecard -> {md_path}")
    print("\n" + md)
    return report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="satdesign-bench",
        description="SatDesign-Bench: Vendor-Neutral 4-Tier Spacecraft Conceptual Design Benchmark Suite",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run benchmark tiers against an adapter")
    p_run.add_argument(
        "--adapter",
        required=True,
        choices=["baseline_smad", "pure_llm", "satdesign_http", "satdesign_local", "openai_agent"],
        help="Target spacecraft designer or LLM agent adapter",
    )
    p_run.add_argument("--tiers", default="L1,L2,L3", help="Comma-separated tiers to run (e.g. L1,L2,L3 or L4)")
    p_run.add_argument("--url", default="http://127.0.0.1:8786", help="Base URL for satdesign_http")
    p_run.add_argument("--studio-path", default="", help="Local path to satellite_design repo for satdesign_local")
    p_run.add_argument("--verifier-adapter", default="baseline_smad", help="Physics verifier adapter for openai_agent")
    p_run.add_argument("--model", default="deepseek-chat", help="LLM model name for openai_agent")
    p_run.add_argument("--llm-base-url", default=None, help="OpenAI-compatible base URL")
    p_run.add_argument("--api-key", default=None, help="OpenAI-compatible API key")
    p_run.add_argument("--out", default="", help="Output JSON report path (also writes .md scorecard)")

    p_lb = sub.add_parser("leaderboard", help="Generate Markdown leaderboard from saved JSON reports")
    p_lb.add_argument("reports", nargs="+", help="Paths to JSON benchmark report files")
    p_lb.add_argument("--out", default="", help="Optional path to save leaderboard Markdown")

    args = parser.parse_args(argv)
    if args.command == "run":
        run_benchmark_cli(args)
        return 0
    if args.command == "leaderboard":
        md = format_leaderboard_markdown([Path(p) for p in args.reports])
        if args.out:
            out_fp = Path(args.out)
            out_fp.parent.mkdir(parents=True, exist_ok=True)
            out_fp.write_text(md, encoding="utf-8")
            print(f"Saved leaderboard -> {out_fp}")
        print("\n" + md)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
