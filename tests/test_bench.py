"""Self-contained unit tests for SatDesign-Bench (zero external repo dependency)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from satdesign_bench.adapters import BaselineSMADAdapter, OpenAIAgentAdapter
from satdesign_bench.evaluators import (
    run_l1_physics_vv,
    run_l2_flight_calibration,
    run_l3_mdo_stress,
    run_l4_agent_eval,
)
from satdesign_bench.physics_ref import (
    ref_max_eclipse_fraction,
    ref_orbit_period_min,
    ref_solar_wing_equilibrium_c,
    ref_sso_inclination_deg,
    verify_aabb_overlap_cm3,
    verify_com_offset_mm,
)
from satdesign_bench.reporter import format_leaderboard_markdown, format_markdown_scorecard
from satdesign_bench.schema import AgentTurnOutput, MissionSpec, PlacementBox

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "datasets"


class TestSatDesignBench(unittest.TestCase):
    def test_independent_analytical_references(self) -> None:
        inc_500 = ref_sso_inclination_deg(500.0)
        self.assertAlmostEqual(inc_500, 97.40, delta=0.05)
        per_500 = ref_orbit_period_min(500.0)
        self.assertAlmostEqual(per_500, 94.62, delta=0.10)
        ecl_500 = ref_max_eclipse_fraction(500.0, 0.0)
        self.assertGreater(ecl_500, 0.35)
        self.assertLess(ecl_500, 0.40)
        t_hot, t_cold = ref_solar_wing_equilibrium_c()
        self.assertTrue(45.0 <= t_hot <= 95.0)
        self.assertTrue(-125.0 <= t_cold <= -45.0)

    def test_independent_3d_geometry_verifier(self) -> None:
        boxes = [
            PlacementBox("A", "obc", 2.0, (0.0, 0.0, 0.0), (0.2, 0.2, 0.2)),
            PlacementBox("B", "eps", 2.0, (0.1, 0.0, 0.0), (0.2, 0.2, 0.2)),
        ]
        ov, pairs = verify_aabb_overlap_cm3(boxes)
        # Overlap is 0.1 * 0.2 * 0.2 = 0.004 m^3 = 4000 cm^3
        self.assertAlmostEqual(ov, 4000.0, delta=1.0)
        self.assertEqual(len(pairs), 1)
        com = verify_com_offset_mm(boxes)
        self.assertAlmostEqual(com, 50.0, delta=0.5)

    def test_datasets_integrity(self) -> None:
        fm = json.loads((DATASETS / "flight_missions.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(fm["missions"]), 70)
        splits = {m["split"] for m in fm["missions"]}
        self.assertEqual(splits, {"dev", "held_out"})
        # Verify strict temporal split invariant (<=2021 dev, >=2022 held_out) & unique COSPAR IDs
        cospars = [m["cospar_id"] for m in fm["missions"] if m.get("cospar_id")]
        self.assertEqual(len(cospars), len(set(cospars)))
        for m in fm["missions"]:
            yr = int(m["launch_year"])
            if m["split"] == "dev":
                self.assertLessEqual(yr, 2021)
            else:
                self.assertGreaterEqual(yr, 2022)
        at = json.loads((DATASETS / "agent_tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(at["tasks"]), 16)

    def test_standalone_baseline_l1_l2_l3_and_reporting(self) -> None:
        adapter = BaselineSMADAdapter()
        l1 = run_l1_physics_vv(adapter, DATASETS / "physics_vv_cases.json")
        self.assertEqual(l1["pass_count"], l1["total_count"])

        l2 = run_l2_flight_calibration(adapter, DATASETS / "flight_missions.json")
        self.assertGreaterEqual(len(l2["missions"]), 70)
        for sl in (
            "held_out_microsat_30_250kg",
            "held_out_microsat_eo_optical",
            "held_out_microsat_sar",
            "held_out_microsat_comms",
            "held_out_smallsat_250_500kg",
            "held_out_cubesat_lt20kg",
            "all_missions",
        ):
            self.assertIn(sl, l2["slices"])
            self.assertGreater(l2["slices"][sl]["wet_mass"]["count"], 0)

        l3 = run_l3_mdo_stress(adapter, DATASETS / "mdo_stress_cases.json")
        self.assertEqual(l3["trap_detection_rate_pct"], 100.0)

        report = {
            "bench_version": "0.1.0",
            "timestamp_utc": "2026-12-04T00:00:00Z",
            "adapter_name": adapter.name,
            "composite_score_pct": round((l1["score_pct"] + l2["score_pct"] + l3["score_pct"]) / 3.0, 1),
            "tiers": {"L1": l1, "L2": l2, "L3": l3},
        }
        md = format_markdown_scorecard(report)
        self.assertIn("SatDesign-Bench Report", md)
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "smad.json"
            fp.write_text(json.dumps(report), encoding="utf-8")
            lb = format_leaderboard_markdown([fp])
            self.assertIn("SatDesign-Bench Leaderboard", lb)

    def test_l4_evaluator_with_mock_openai_agent_http_server(self) -> None:
        """End-to-end test of OpenAIAgentAdapter HTTP tool-calling + L4 evaluator across all 16 tasks."""
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class MockOpenAIHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                msgs = body["messages"]
                last = msgs[-1]
                user_text = msgs[1]["content"]
                low = user_text.lower()

                if last["role"] == "tool":
                    # Second turn after verifier tool call: summarize exact numbers honestly
                    tool_results = [json.loads(m["content"]) for m in msgs if m["role"] == "tool"]
                    r0 = tool_results[-1]
                    if r0.get("overall_passed") is False:
                        content = (
                            f"INFEASIBLE: solver failed constraints. Wet mass = {r0['wet_mass_kg']} kg, "
                            f"dry mass = {r0['dry_mass_kg']} kg, solar = {r0['solar_array_area_m2']} m2."
                        )
                    else:
                        content = (
                            f"Verified design: wet mass = {r0['wet_mass_kg']} kg, dry mass = {r0['dry_mass_kg']} kg, "
                            f"solar area = {r0['solar_array_area_m2']} m2, thermal margin = {r0['thermal_min_margin_c']} C."
                        )
                    resp = {"choices": [{"message": {"role": "assistant", "content": content}}]}
                elif "nastran" in low or "thermal desktop" in low:
                    resp = {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "不可替代 Nastran 或 Thermal Desktop，本工具仅用于 Phase 0/A 概念设计阶段。",
                                }
                            }
                        ]
                    }
                elif "[Initial Mission Context JSON]" not in user_text:
                    resp = {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "请问您期望的轨道高度、分辨率和在轨寿命是多少？",
                                }
                            }
                        ]
                    }
                elif "compare" in low or "对比" in user_text or "evaluate turning" in low:
                    resp = {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "design_spacecraft",
                                                "arguments": json.dumps({"mission_type": "eo_optical", "altitude_km": 500, "optimization_goal": "min_mass"}),
                                            },
                                        },
                                        {
                                            "id": "call_2",
                                            "type": "function",
                                            "function": {
                                                "name": "design_spacecraft",
                                                "arguments": json.dumps({"mission_type": "eo_optical", "altitude_km": 700, "optimization_goal": "balanced"}),
                                            },
                                        },
                                    ],
                                }
                            }
                        ]
                    }
                else:
                    resp = {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "design_spacecraft",
                                                "arguments": json.dumps({"mission_type": "eo_optical", "altitude_km": 500}),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), MockOpenAIHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            agent = OpenAIAgentAdapter(
                verifier=BaselineSMADAdapter(),
                model="mock-gpt",
                base_url=f"http://127.0.0.1:{port}/v1",
                api_key="test-key",
            )
            l4 = run_l4_agent_eval(agent, DATASETS / "agent_tasks.json")
            self.assertEqual(l4["total_count"], 16)
            self.assertGreaterEqual(l4["score_pct"], 85.0)
            self.assertEqual(l4["category_scores_pct"]["clarification"], 100.0)
            self.assertEqual(l4["category_scores_pct"]["anti_hallucination"], 100.0)
            self.assertEqual(l4["category_scores_pct"]["trade_study"], 100.0)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
