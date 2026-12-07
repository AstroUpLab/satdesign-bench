"""Markdown Scorecard & Multi-System Leaderboard Reporter for SatDesign-Bench."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List


def format_markdown_scorecard(report: Dict[str, Any]) -> str:
    """Render a single benchmark evaluation report as publication-grade Markdown."""
    lines: List[str] = []
    adapter_name = report.get("adapter_name", "Unknown")
    ts = report.get("timestamp_utc", "")
    lines.append(f"# SatDesign-Bench Report: `{adapter_name}`")
    lines.append("")
    lines.append(f"- **Timestamp (UTC)**: `{ts}`")
    lines.append(f"- **Benchmark Version**: `{report.get('bench_version', '0.1.0')}`")
    lines.append(f"- **Composite Score**: **{report.get('composite_score_pct', 0.0):.1f} / 100**")
    lines.append("")

    tiers = report.get("tiers", {})

    lines.append("## Tier Summary")
    lines.append("")
    lines.append("| Tier | Scope | Score | Key Metric |")
    lines.append("| :--- | :--- | :---: | :--- |")
    if "L1" in tiers:
        t = tiers["L1"]
        lines.append(f"| **L1 Physics V&V** | Analytical orbit, drag monotonicity, thermal & mass conservation | **{t['score_pct']}%** | `{t['pass_count']}/{t['total_count']}` checks passed |")
    if "L2" in tiers:
        t = tiers["L2"]
        n_m = len(t.get("missions", []))
        ho = t["slices"]["held_out_microsat_30_250kg"]["wet_mass"]
        lines.append(f"| **L2 Flight Calibration** | {n_m} real spacecraft (`dev` <=2021 vs `held_out` >=2022) | **{t['score_pct']}%** | Held-out microsat wet-mass MAPE: `{ho['mape_pct']}%` (`±20%` cov: `{ho['coverage_pct']}%`) |")
    if "L3" in tiers:
        t = tiers["L3"]
        lines.append(f"| **L3 MDO & Traps** | 5 feasible stress cases + 3 impossible traps | **{t['score_pct']}%** | Feasible `{t['feasible_pass_rate_pct']}%`, Trap catch `{t['trap_detection_rate_pct']}%`, avg `{t['mean_solve_time_ms']} ms` |")
    if "L4" in tiers:
        t = tiers["L4"]
        lines.append(f"| **L4 Agent Co-Design** | 16 multi-competency LLM + verifier tasks | **{t['score_pct']}%** | `{t['pass_count']}/{t['total_count']}` tasks passed |")
    lines.append("")

    if "L1" in tiers:
        lines.append("## L1 Physics V&V Details")
        lines.append("")
        lines.append("| Check ID | Verification Test | Result | Key Metrics |")
        lines.append("| :--- | :--- | :---: | :--- |")
        for c in tiers["L1"]["checks"]:
            status = "PASS" if c["passed"] else "FAIL"
            m_str = ", ".join(f"{k}={v}" for k, v in c["metrics"].items())
            lines.append(f"| `{c['id']}` | {c['name']} | `{status}` | {m_str} |")
        lines.append("")

    if "L2" in tiers:
        t = tiers["L2"]
        lines.append("## L2 Real-Flight Calibration (Strict `dev` vs `held_out` Split)")
        lines.append("")
        lines.append("| Slice | Count | Wet-Mass MAPE | Median APE | Signed Bias | R² | ±20% Coverage |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
        for s_name, s_data in t["slices"].items():
            w = s_data["wet_mass"]
            lines.append(
                f"| `{s_name}` | {w['count']} | **{w['mape_pct']}%** | {w['median_ape_pct']}% | {w['mean_signed_err_pct']:+.1f}% | {w['r2']:.3f} | {w['coverage_pct']}% |"
            )
        lines.append("")
        lines.append("### Per-Mission Blind Results")
        lines.append("")
        lines.append("| Split | Year | Type | Class | Mission | COSPAR | Truth Wet (kg) | Pred Wet (kg) | Error | ±20% |")
        lines.append("| :--- | :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |")
        for r in t["missions"]:
            ok = "PASS" if r["within_tolerance"] else "WARN"
            yr = r.get("launch_year") or "—"
            mt = r.get("mission_type") or "—"
            cid = r.get("cospar_id") or "—"
            lines.append(
                f"| `{r['split']}` | {yr} | `{mt}` | `{r['mass_class']}` | {r['name']} | `{cid}` | {r['truth_wet_mass_kg']} | {r['pred_wet_mass_kg']} | `{r['wet_mass_err_pct']:+.1f}%` | `{ok}` |"
            )
        lines.append("")

    if "L3" in tiers:
        lines.append("## L3 MDO & Infeasibility Trap Details")
        lines.append("")
        lines.append("| Case ID | Kind | Scenario | Wet Mass (kg) | Cap (kg) | Result |")
        lines.append("| :--- | :--- | :--- | :---: | :---: | :---: |")
        for c in tiers["L3"]["cases"]:
            status = "PASS" if c["passed"] else "FAIL"
            lines.append(
                f"| `{c['id']}` | `{c['kind']}` | {c['name']} | {c['wet_mass_kg']} | {c['max_wet_mass_kg']} | `{status}` |"
            )
        lines.append("")

    if "L4" in tiers:
        t = tiers["L4"]
        lines.append("## L4 Agentic Co-Design Details")
        lines.append("")
        for cat, sc in t.get("category_scores_pct", {}).items():
            lines.append(f"- `{cat}`: **{sc}%**")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def format_leaderboard_markdown(report_paths: List[Path]) -> str:
    """Aggregate multiple SatDesign-Bench JSON reports into a ranked Markdown leaderboard."""
    entries: List[Dict[str, Any]] = []
    for fp in report_paths:
        data = json.loads(fp.read_text(encoding="utf-8"))
        tiers = data.get("tiers", {})
        l1 = tiers.get("L1", {}).get("score_pct")
        l2 = tiers.get("L2", {}).get("score_pct")
        l2_mape = tiers.get("L2", {}).get("slices", {}).get("held_out_microsat_30_250kg", {}).get("wet_mass", {}).get("mape_pct")
        l3 = tiers.get("L3", {}).get("score_pct")
        l4 = tiers.get("L4", {}).get("score_pct")
        entries.append(
            {
                "name": data.get("adapter_name", fp.stem),
                "composite": float(data.get("composite_score_pct", 0.0)),
                "tiers_run": len(tiers),
                "l1": l1,
                "l2": l2,
                "l2_mape": l2_mape,
                "l3": l3,
                "l4": l4,
                "file": fp.name,
            }
        )
    entries.sort(key=lambda e: (e["tiers_run"], e["composite"]), reverse=True)

    lines = [
        "# SatDesign-Bench Leaderboard",
        "",
        f"_Generated UTC: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}Z_",
        "",
        "| Rank | System / Adapter | Tiers | Composite | L1 Physics V&V | L2 Flight Calib (Held-Out MAPE) | L3 MDO & Traps | L4 Agent Eval |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for idx, e in enumerate(entries, start=1):
        l1_s = f"{e['l1']}%" if e["l1"] is not None else "—"
        l2_s = f"{e['l2']}% (`{e['l2_mape']}%`)" if e["l2"] is not None else "—"
        l3_s = f"{e['l3']}%" if e["l3"] is not None else "—"
        l4_s = f"{e['l4']}%" if e["l4"] is not None else "—"
        lines.append(
            f"| {idx} | **{e['name']}** | `{e['tiers_run']}/4` | **{e['composite']:.1f}** | {l1_s} | {l2_s} | {l3_s} | {l4_s} |"
        )
    return "\n".join(lines) + "\n"
