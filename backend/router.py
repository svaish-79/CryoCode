"""Bidirectional multi-objective A* router and 4D departure sweep for BreatheMap.

Reads the pre-baked gzipped corridor graph (from local disk or Amazon S3 bytes),
scores all edges using dose_model.py, and computes:
  - Fastest route (minimum travel time)
  - Cleanest route (minimum inhaled PM2.5 dose within max_detour_min)
  - Balanced route (best Pareto dose reduction per extra minute)
  - 12-hour departure window sweep tied to boundary-layer height (inversion lift)

100% Python standard library.
"""

from __future__ import annotations

import gzip
import heapq
import json
import math
from pathlib import Path
from typing import Any

from dose_model import (
    ACTIVITY_PROFILES,
    CPCB_PM25_24H,
    WHO_PM25_24H,
    build_segment_note,
    compute_edge_air_risk,
    evaluate_edge_traversal,
    min_cost_bounds,
)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


class CorridorGraph:
    def __init__(self, data: dict[str, Any]) -> None:
        self.corridor_id: str = data["corridor_id"]
        self.name: str = data["name"]
        self.bbox: list[float] = data["bbox"]
        self.center: list[float] = data["center"]
        self.baked_at: str = data.get("baked_at", "")
        self.sources: dict[str, str] = data.get("sources", {})
        self.landmarks: list[dict[str, Any]] = data.get("landmarks", [])
        self.landmark_by_id: dict[str, dict[str, Any]] = {
            lm["id"]: lm for lm in self.landmarks
        }
        # Each node: [lat, lon, elev_m, is_signal]
        self.nodes: list[list[Any]] = data["nodes"]
        self.edges: list[dict[str, Any]] = data["edges"]
        self.n_nodes: int = len(self.nodes)

        # Build compact directed adjacency: adj[u] = [(v, edge_idx, forward), ...]
        self.adj: list[list[tuple[int, int, bool]]] = [[] for _ in range(self.n_nodes)]
        for idx, e in enumerate(self.edges):
            u, v = e["u"], e["v"]
            self.adj[u].append((v, idx, True))
            self.adj[v].append((u, idx, False))

    @classmethod
    def from_gzip_bytes(cls, raw_gz: bytes) -> "CorridorGraph":
        return cls(json.loads(gzip.decompress(raw_gz).decode("utf-8")))

    @classmethod
    def from_gzip_path(cls, path: Path) -> "CorridorGraph":
        return cls.from_gzip_bytes(path.read_bytes())

    def metadata(self) -> dict[str, Any]:
        return {
            "corridor_id": self.corridor_id,
            "name": self.name,
            "bbox": self.bbox,
            "center": self.center,
            "node_count": self.n_nodes,
            "edge_count": len(self.edges),
            "signal_count": sum(1 for n in self.nodes if int(n[3]) == 1),
            "landmarks": self.landmarks,
            "baked_at": self.baked_at,
            "sources": self.sources,
        }

    def resolve_node(self, ref: Any) -> int:
        if isinstance(ref, int) and 0 <= ref < self.n_nodes:
            return ref
        if isinstance(ref, str) and ref in self.landmark_by_id:
            return int(self.landmark_by_id[ref]["node"])
        if isinstance(ref, dict) and "lat" in ref and "lon" in ref:
            return self.snap_latlon(float(ref["lat"]), float(ref["lon"]))
        raise ValueError(f"Invalid origin/destination reference: {ref!r}")

    def snap_latlon(self, lat: float, lon: float) -> int:
        best_idx = 0
        best_d2 = float("inf")
        cos_lat = math.cos(math.radians(self.center[0]))
        for idx, n in enumerate(self.nodes):
            dy = n[0] - lat
            dx = (n[1] - lon) * cos_lat
            d2 = dx * dx + dy * dy
            if d2 < best_d2:
                best_d2 = d2
                best_idx = idx
        return best_idx

    def score_edges_for_env(
        self, env: dict[str, Any]
    ) -> list[tuple[float, float, float, bool, str]]:
        """Score every undirected edge's air risk (mu_pm25, sigma_pm25, mu_pm10, high_unc, tag)."""
        return [
            compute_edge_air_risk(e["highway"], e["bearing_deg"], env)
            for e in self.edges
        ]

    def _heuristic_dist(self, u: int, goal_lat: float, goal_lon: float, cos_lat: float) -> float:
        nu = self.nodes[u]
        dy = (goal_lat - nu[0]) * 111_320.0
        dx = (goal_lon - nu[1]) * 111_320.0 * cos_lat
        return math.hypot(dx, dy)

    def _astar(
        self,
        origin: int,
        dest: int,
        risks: list[tuple[float, float, float, bool, str]],
        activity: str,
        cautious_mode: bool,
        alpha: float,
        min_time_m: float,
        min_dose_m: float,
    ) -> tuple[list[tuple[int, bool]], float, float]:
        """Run A* minimizing (time_s + alpha * dose_ug).

        Returns (edge_steps, total_time_s, total_dose_ug).
        """
        if origin == dest:
            return ([], 0.0, 0.0)

        goal_lat = float(self.nodes[dest][0])
        goal_lon = float(self.nodes[dest][1])
        cos_lat = math.cos(math.radians(goal_lat))
        h_scale = min_time_m + alpha * min_dose_m

        g_score: dict[int, float] = {origin: 0.0}
        time_at: dict[int, float] = {origin: 0.0}
        dose_at: dict[int, float] = {origin: 0.0}
        prev: dict[int, tuple[int, int, bool]] = {}

        h0 = self._heuristic_dist(origin, goal_lat, goal_lon, cos_lat) * h_scale
        heap: list[tuple[float, float, int]] = [(h0, 0.0, origin)]
        visited: set[int] = set()

        while heap:
            _, cur_g, u = heapq.heappop(heap)
            if u in visited:
                continue
            visited.add(u)
            if u == dest:
                break

            cur_t = time_at[u]
            cur_d = dose_at[u]

            for v, e_idx, fwd in self.adj[u]:
                if v in visited:
                    continue
                edge = self.edges[e_idx]
                mu25, sig25, mu10, _, _ = risks[e_idx]
                grade = edge["grade_pct"] if fwd else -edge["grade_pct"]
                to_sig = int(self.nodes[v][3]) == 1

                et, ed, *_ = evaluate_edge_traversal(
                    edge["len_m"],
                    grade,
                    to_sig,
                    edge["highway"],
                    mu25,
                    sig25,
                    mu10,
                    activity,
                    cautious_mode,
                )
                step_cost = et + alpha * ed
                tentative_g = cur_g + step_cost

                if tentative_g < g_score.get(v, float("inf")):
                    g_score[v] = tentative_g
                    time_at[v] = cur_t + et
                    dose_at[v] = cur_d + ed
                    prev[v] = (u, e_idx, fwd)
                    hv = self._heuristic_dist(v, goal_lat, goal_lon, cos_lat) * h_scale
                    heapq.heappush(heap, (tentative_g + hv, tentative_g, v))

        if dest not in prev:
            raise RuntimeError(f"No path found between node {origin} and node {dest}")

        steps: list[tuple[int, bool]] = []
        cur = dest
        while cur != origin:
            p_node, e_idx, fwd = prev[cur]
            steps.append((e_idx, fwd))
            cur = p_node
        steps.reverse()
        return (steps, time_at[dest], dose_at[dest])

    def _materialize_route(
        self,
        label: str,
        steps: list[tuple[int, bool]],
        risks: list[tuple[float, float, float, bool, str]],
        activity: str,
        cautious_mode: bool,
    ) -> dict[str, Any]:
        coords: list[list[float]] = []
        segments: list[dict[str, Any]] = []
        elev_profile: list[dict[str, float]] = []

        cum_dist = 0.0
        cum_t = 0.0
        cum_dose = 0.0
        cum_upper = 0.0
        cum_bronch = 0.0
        cum_deep = 0.0
        signal_stops = 0
        high_unc_m = 0.0
        elev_gain = 0.0
        weighted_pm25 = 0.0
        max_ve = 0.0

        for e_idx, fwd in steps:
            edge = self.edges[e_idx]
            mu25, sig25, mu10, high_unc, canyon_tag = risks[e_idx]
            u_node = edge["u"] if fwd else edge["v"]
            v_node = edge["v"] if fwd else edge["u"]
            grade = edge["grade_pct"] if fwd else -edge["grade_pct"]
            to_sig = int(self.nodes[v_node][3]) == 1

            et, ed, eff_pm25, ve, wait_s, upper_ug, bronch_ug, deep_ug = (
                evaluate_edge_traversal(
                    edge["len_m"],
                    grade,
                    to_sig,
                    edge["highway"],
                    mu25,
                    sig25,
                    mu10,
                    activity,
                    cautious_mode,
                )
            )

            geom = edge["geom"] if fwd else list(reversed(edge["geom"]))
            if not coords:
                coords.extend(geom)
            else:
                coords.extend(geom[1:])

            eu = float(self.nodes[u_node][2])
            ev = float(self.nodes[v_node][2])
            if not elev_profile:
                elev_profile.append({"dist_m": 0.0, "elev_m": round(eu, 1)})

            cum_dist += edge["len_m"]
            cum_t += et
            cum_dose += ed
            cum_upper += upper_ug
            cum_bronch += bronch_ug
            cum_deep += deep_ug
            weighted_pm25 += eff_pm25 * edge["len_m"]
            if to_sig:
                signal_stops += 1
            if high_unc:
                high_unc_m += edge["len_m"]
            if ev > eu:
                elev_gain += ev - eu
            if ve > max_ve:
                max_ve = ve

            elev_profile.append({"dist_m": round(cum_dist, 1), "elev_m": round(ev, 1)})
            mid = geom[len(geom) // 2]
            segments.append(
                {
                    "edge_id": e_idx,
                    "name": edge["name"] or edge["highway"].replace("_", " ").title(),
                    "highway": edge["highway"],
                    "len_m": round(edge["len_m"], 1),
                    "cum_dist_m": round(cum_dist, 1),
                    "time_s": round(et, 1),
                    "cum_time_s": round(cum_t, 1),
                    "dose_ug": round(ed, 3),
                    "cum_dose_ug": round(cum_dose, 3),
                    "grade_pct": round(grade, 2),
                    "ve_l_min": round(ve, 1),
                    "pm25_mu": round(mu25, 1),
                    "pm25_sigma": round(sig25, 1),
                    "pm25_eff": round(eff_pm25, 1),
                    "pm10_mu": round(mu10, 1),
                    "is_signal": to_sig,
                    "wait_s": round(wait_s, 1),
                    "canyon_tag": canyon_tag,
                    "high_uncertainty": high_unc,
                    "upper_ug": round(upper_ug, 3),
                    "bronchial_ug": round(bronch_ug, 3),
                    "deep_ug": round(deep_ug, 3),
                    "lat": mid[0],
                    "lon": mid[1],
                    "note": build_segment_note(
                        edge["highway"],
                        edge["name"],
                        grade,
                        ve,
                        wait_s,
                        canyon_tag,
                        high_unc,
                    ),
                }
            )

        avg_pm25 = weighted_pm25 / max(cum_dist, 1.0)
        return {
            "id": label,
            "summary": {
                "distance_m": round(cum_dist, 1),
                "time_s": round(cum_t, 1),
                "time_min": round(cum_t / 60.0, 1),
                "dose_ug": round(cum_dose, 2),
                "avg_pm25": round(avg_pm25, 1),
                "elev_gain_m": round(elev_gain, 1),
                "peak_ve_l_min": round(max_ve, 1),
                "signal_stops": signal_stops,
                "high_uncertainty_pct": round(100.0 * high_unc_m / max(cum_dist, 1.0), 1),
                "deposition_ug": {
                    "upper_airway": round(cum_upper, 2),
                    "tracheobronchial": round(cum_bronch, 2),
                    "deep_alveolar": round(cum_deep, 2),
                },
            },
            "coordinates": coords,
            "elevation_profile": elev_profile,
            "segments": segments,
        }

    def route(
        self,
        origin_ref: Any,
        dest_ref: Any,
        env: dict[str, Any],
        activity: str = "walk",
        max_detour_min: float = 6.0,
        cautious_mode: bool = False,
        risks: list[tuple[float, float, float, bool, str]] | None = None,
    ) -> dict[str, Any]:
        if activity not in ACTIVITY_PROFILES:
            raise ValueError(f"Unsupported activity '{activity}'. Choices: {list(ACTIVITY_PROFILES)}")

        origin = self.resolve_node(origin_ref)
        dest = self.resolve_node(dest_ref)
        if origin == dest:
            raise ValueError("Origin and destination resolve to the same junction. Pick two distinct points.")

        edge_risks = risks if risks is not None else self.score_edges_for_env(env)
        min_pm25 = min(r[0] for r in edge_risks)
        min_time_m, min_dose_m = min_cost_bounds(activity, min_pm25)

        fastest_steps, fastest_t, fastest_d = self._astar(
            origin, dest, edge_risks, activity, cautious_mode, 0.0, min_time_m, min_dose_m
        )
        max_allowed_t = fastest_t + max(0.0, float(max_detour_min)) * 60.0

        # Explore Pareto trade-offs from time-focused to strongly dose-focused
        alphas = [2.0, 5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 320.0]
        candidates: list[tuple[tuple[int, ...], list[tuple[int, bool]], float, float]] = [
            (tuple(e for e, _ in fastest_steps), fastest_steps, fastest_t, fastest_d)
        ]
        seen_sigs = {candidates[0][0]}

        for alpha in alphas:
            steps, t_s, d_ug = self._astar(
                origin, dest, edge_risks, activity, cautious_mode, alpha, min_time_m, min_dose_m
            )
            sig = tuple(e for e, _ in steps)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                candidates.append((sig, steps, t_s, d_ug))

        feasible = [c for c in candidates if c[2] <= max_allowed_t + 1.0]
        if not feasible:
            feasible = [candidates[0]]

        # Cleanest = lowest inhaled dose inside user's max detour window
        cleanest_cand = min(feasible, key=lambda c: (c[3], c[2]))

        # Balanced = best dose reduction per extra minute among distinct feasible routes
        balanced_cand = cleanest_cand
        best_ratio = -1.0
        for c in feasible:
            if c[0] in (candidates[0][0], cleanest_cand[0]):
                continue
            extra_min = max(0.15, (c[2] - fastest_t) / 60.0)
            saved_ug = fastest_d - c[3]
            if saved_ug > 0.05:
                ratio = saved_ug / extra_min
                if ratio > best_ratio:
                    best_ratio = ratio
                    balanced_cand = c

        routes = {
            "fastest": self._materialize_route("fastest", candidates[0][1], edge_risks, activity, cautious_mode),
            "balanced": self._materialize_route("balanced", balanced_cand[1], edge_risks, activity, cautious_mode),
            "cleanest": self._materialize_route("cleanest", cleanest_cand[1], edge_risks, activity, cautious_mode),
        }

        f_dose = routes["fastest"]["summary"]["dose_ug"]
        c_dose = routes["cleanest"]["summary"]["dose_ug"]
        f_time = routes["fastest"]["summary"]["time_min"]
        c_time = routes["cleanest"]["summary"]["time_min"]
        saved_pct = round(100.0 * (f_dose - c_dose) / max(f_dose, 1e-6), 1)

        return {
            "corridor_id": self.corridor_id,
            "activity": activity,
            "activity_label": ACTIVITY_PROFILES[activity][5],
            "cautious_mode": cautious_mode,
            "max_detour_min": round(float(max_detour_min), 1),
            "origin": {
                "node": origin,
                "lat": self.nodes[origin][0],
                "lon": self.nodes[origin][1],
            },
            "destination": {
                "node": dest,
                "lat": self.nodes[dest][0],
                "lon": self.nodes[dest][1],
            },
            "environment": {
                "time_iso": env.get("time_iso", ""),
                "pm2_5": round(float(env.get("pm2_5", 0.0)), 1),
                "pm10": round(float(env.get("pm10", 0.0)), 1),
                "wind_speed_10m": round(float(env.get("wind_speed_10m", 0.0)), 1),
                "wind_direction_10m": round(float(env.get("wind_direction_10m", 0.0)), 1),
                "boundary_layer_height": round(float(env.get("boundary_layer_height", 0.0)), 0),
                "temperature_2m": round(float(env.get("temperature_2m", 0.0)), 1),
                "relative_humidity_2m": round(float(env.get("relative_humidity_2m", 0.0)), 0),
                "staleness_min": round(float(env.get("staleness_min", 0.0)), 0),
            },
            "comparison": {
                "dose_saved_ug": round(f_dose - c_dose, 2),
                "dose_saved_pct": saved_pct,
                "extra_time_min": round(c_time - f_time, 1),
                "who_pm25_24h": WHO_PM25_24H,
                "cpcb_pm25_24h": CPCB_PM25_24H,
            },
            "routes": routes,
            "disclaimer": (
                "Modeled inhaled-dose estimate using Open-Meteo CAMS/ECMWF grids, "
                "Copernicus DEM elevation, and OpenStreetMap road geometry — not a "
                "street-side sensor reading or medical advice."
            ),
        }

    def sweep_hours(
        self,
        origin_ref: Any,
        dest_ref: Any,
        hourly_envs: list[dict[str, Any]],
        activity: str = "walk",
        max_detour_min: float = 6.0,
        cautious_mode: bool = False,
    ) -> dict[str, Any]:
        """4D space x time sweep: compute optimal route + dose for each hourly window."""
        origin = self.resolve_node(origin_ref)
        dest = self.resolve_node(dest_ref)
        if origin == dest:
            raise ValueError("Origin and destination resolve to the same junction.")

        windows: list[dict[str, Any]] = []
        for idx, env in enumerate(hourly_envs):
            edge_risks = self.score_edges_for_env(env)
            min_pm25 = min(r[0] for r in edge_risks)
            min_time_m, min_dose_m = min_cost_bounds(activity, min_pm25)

            _, fast_t, fast_d = self._astar(
                origin, dest, edge_risks, activity, cautious_mode, 0.0, min_time_m, min_dose_m
            )
            best_t, best_d = fast_t, fast_d
            max_allowed_t = fast_t + max(0.0, float(max_detour_min)) * 60.0

            # Lean 3-step alpha check keeps 12-hour Lambda sweep snappy
            for alpha in (15.0, 60.0, 240.0):
                _, t_s, d_ug = self._astar(
                    origin, dest, edge_risks, activity, cautious_mode, alpha, min_time_m, min_dose_m
                )
                if t_s <= max_allowed_t + 1.0 and d_ug < best_d:
                    best_d = d_ug
                    best_t = t_s

            windows.append(
                {
                    "hour_offset": idx,
                    "time_iso": env.get("time_iso", ""),
                    "pm2_5": round(float(env.get("pm2_5", 0.0)), 1),
                    "boundary_layer_height": round(float(env.get("boundary_layer_height", 0.0)), 0),
                    "wind_speed_10m": round(float(env.get("wind_speed_10m", 0.0)), 1),
                    "fastest_dose_ug": round(fast_d, 2),
                    "cleanest_dose_ug": round(best_d, 2),
                    "fastest_time_min": round(fast_t / 60.0, 1),
                    "cleanest_time_min": round(best_t / 60.0, 1),
                    "saved_pct": round(100.0 * (fast_d - best_d) / max(fast_d, 1e-6), 1),
                }
            )

        best_win = min(windows, key=lambda w: w["cleanest_dose_ug"])
        now_win = windows[0]
        wait_saving = round(now_win["cleanest_dose_ug"] - best_win["cleanest_dose_ug"], 2)
        wait_pct = round(
            100.0 * wait_saving / max(now_win["cleanest_dose_ug"], 1e-6), 1
        )
        return {
            "corridor_id": self.corridor_id,
            "activity": activity,
            "cautious_mode": cautious_mode,
            "windows": windows,
            "recommended_hour_offset": best_win["hour_offset"],
            "recommended_time_iso": best_win["time_iso"],
            "wait_vs_now_saved_ug": wait_saving,
            "wait_vs_now_saved_pct": wait_pct,
        }