"""Automated unit tests + landmark showcase scan for BreatheMap engine."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from dose_model import (
    compute_edge_air_risk,
    evaluate_edge_traversal,
    inversion_trapping_factor,
)
from router import CorridorGraph

GRAPH_PATH = ROOT / "data" / "corridors" / "blr-central.json.gz"
SAMPLE_ENV = {
    "time_iso": "2026-12-19T01:30Z",
    "pm2_5": 52.0,
    "pm10": 98.0,
    "wind_speed_10m": 6.5,
    "wind_direction_10m": 90.0,
    "boundary_layer_height": 220.0,
    "temperature_2m": 15.0,
    "relative_humidity_2m": 82.0,
    "staleness_min": 15.0,
}


class DoseModelPhysicsTests(unittest.TestCase):
    def test_low_boundary_layer_increases_trapping(self) -> None:
        self.assertGreater(
            inversion_trapping_factor(200.0),
            inversion_trapping_factor(900.0),
        )

    def test_crosswind_traps_more_than_parallel_flush_on_arterial(self) -> None:
        # Wind from 90 deg (East): bearing 90 is parallel (flush), 0 is crosswind (trap)
        mu_flush, *_ = compute_edge_air_risk("primary", 90.0, SAMPLE_ENV)
        mu_trap, *_ = compute_edge_air_risk("primary", 0.0, SAMPLE_ENV)
        self.assertGreater(mu_trap, mu_flush)

    def test_uphill_increases_breathing_rate_and_dose(self) -> None:
        _, dose_flat, _, ve_flat, *_ = evaluate_edge_traversal(
            200.0, 0.0, False, "secondary", 40.0, 8.0, 75.0, "jog", False
        )
        _, dose_up, _, ve_up, *_ = evaluate_edge_traversal(
            200.0, 4.0, False, "secondary", 40.0, 8.0, 75.0, "jog", False
        )
        self.assertGreater(ve_up, ve_flat)
        self.assertGreater(dose_up, dose_flat)

    def test_signal_idle_adds_time_and_dose(self) -> None:
        t_no, d_no, *_ = evaluate_edge_traversal(
            150.0, 0.0, False, "primary", 45.0, 10.0, 85.0, "walk", False
        )
        t_sig, d_sig, _, _, wait_s, *_ = evaluate_edge_traversal(
            150.0, 0.0, True, "primary", 45.0, 10.0, 85.0, "walk", False
        )
        self.assertGreater(wait_s, 0.0)
        self.assertGreater(t_sig, t_no)
        self.assertGreater(d_sig, d_no)

    def test_cautious_p90_raises_effective_dose(self) -> None:
        _, d_std, eff_std, *_ = evaluate_edge_traversal(
            200.0, 0.0, False, "primary", 45.0, 13.5, 85.0, "walk", False
        )
        _, d_p90, eff_p90, *_ = evaluate_edge_traversal(
            200.0, 0.0, False, "primary", 45.0, 13.5, 85.0, "walk", True
        )
        self.assertGreater(eff_p90, eff_std)
        self.assertGreater(d_p90, d_std)


class BlrCorridorIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not GRAPH_PATH.exists():
            raise unittest.SkipTest("Baked corridor graph not present locally")
        cls.graph = CorridorGraph.from_gzip_path(GRAPH_PATH)

    def test_landmark_routes_and_scan_signals(self) -> None:
        pairs = [
            ("vidhana_soudha", "mg_road_metro"),
            ("vidhana_soudha", "indiranagar_metro"),
            ("cubbon_park", "brigade_road"),
            ("cubbon_park", "ulsoor_lake"),
            ("cubbon_park", "indiranagar_metro"),
            ("brigade_road", "indiranagar_metro"),
        ]
        print("\n--- Bengaluru Landmark Showcase Scan (jog, PBL=220m, PM2.5=52) ---")
        for orig, dest in pairs:
            r = self.graph.route(orig, dest, SAMPLE_ENV, activity="jog", max_detour_min=6)
            f = r["routes"]["fastest"]["summary"]
            c = r["routes"]["cleanest"]["summary"]
            comp = r["comparison"]
            self.assertLessEqual(c["dose_ug"], f["dose_ug"] + 0.01)
            print(
                f"  {orig:18s} -> {dest:18s} | "
                f"Fast {f['dose_ug']:5.1f} ug ({f['time_min']:4.1f}m, {f['signal_stops']} sig) | "
                f"Clean {c['dose_ug']:5.1f} ug ({c['time_min']:4.1f}m, {c['signal_stops']} sig) | "
                f"Saved {comp['dose_saved_pct']:4.1f}% (+{comp['extra_time_min']:.1f}m)"
            )

    def test_12_hour_sweep(self) -> None:
        hourly = []
        for h in range(12):
            pbl = 200.0 + h * 110.0  # Morning inversion lifting
            pm25 = max(20.0, 56.0 - h * 2.5)
            hourly.append({**SAMPLE_ENV, "time_iso": f"2026-12-19T{h:02d}:00Z", "boundary_layer_height": pbl, "pm2_5": pm25})
        sw = self.graph.sweep_hours("cubbon_park", "indiranagar_metro", hourly, activity="jog")
        self.assertEqual(len(sw["windows"]), 12)
        self.assertGreater(sw["wait_vs_now_saved_pct"], 0.0)
        print(
            f"\n--- 4D Sweep Test --- best hour offset=+{sw['recommended_hour_offset']}h "
            f"(saves {sw['wait_vs_now_saved_pct']:.1f}% vs leaving now)"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)