"""Deterministic street-canyon & inhaled lung-dose physics model for BreatheMap.

All figures produced here are *modeled estimates* for relative route comparison
and educational visualization — never clinical diagnostics or street-side
sensor measurements.

100% Python standard library.
"""

from __future__ import annotations

import math
from typing import Any

# (emission_factor, canyon_strength, base_uncertainty_frac, signal_idle_boost, display_label)
HIGHWAY_PROFILES: dict[str, tuple[float, float, float, float, str]] = {
    "primary": (1.65, 0.85, 0.30, 1.38, "Major arterial"),
    "primary_link": (1.50, 0.80, 0.30, 1.35, "Arterial ramp"),
    "secondary": (1.15, 0.65, 0.24, 1.28, "Secondary arterial"),
    "secondary_link": (1.05, 0.60, 0.24, 1.25, "Secondary link"),
    "tertiary": (0.72, 0.45, 0.19, 1.18, "Collector road"),
    "tertiary_link": (0.65, 0.42, 0.19, 1.15, "Collector link"),
    "unclassified": (0.45, 0.30, 0.16, 1.08, "Local road"),
    "residential": (0.25, 0.20, 0.13, 1.02, "Residential lane"),
    "living_street": (0.22, 0.18, 0.13, 1.02, "Living street"),
    "cycleway": (0.18, 0.14, 0.14, 1.00, "Cycleway"),
    "pedestrian": (0.16, 0.12, 0.12, 1.00, "Pedestrian lane"),
    "footway": (0.08, 0.08, 0.11, 1.00, "Park / footway"),
    "path": (0.08, 0.08, 0.11, 1.00, "Park path"),
}
DEFAULT_HW_PROFILE = (0.45, 0.30, 0.16, 1.05, "Local road")

# Expected red-light wait time (s) = P(arriving on red) * typical cycle wait
SIGNAL_WAIT_S: dict[str, float] = {
    "primary": 24.0,
    "primary_link": 22.0,
    "secondary": 20.0,
    "secondary_link": 18.0,
    "tertiary": 14.0,
    "tertiary_link": 12.0,
}
DEFAULT_SIGNAL_WAIT_S = 9.0

# (base_speed_m_s, base_ve_l_min, base_nasal_frac, uphill_ve_slope, downhill_ve_slope, label)
ACTIVITY_PROFILES: dict[str, tuple[float, float, float, float, float, str]] = {
    "stroll": (1.15, 11.5, 0.85, 0.085, 0.030, "Stroll"),
    "walk": (1.45, 18.5, 0.65, 0.110, 0.035, "Brisk walk"),
    "jog": (2.65, 46.0, 0.28, 0.120, 0.040, "Jog"),
    "cycle": (4.40, 34.0, 0.38, 0.145, 0.055, "Cycle"),
}

# P90 one-sided z-score for Cautious (Asthma / sensitive) mode
Z_P90 = 1.2816
HIGH_UNCERTAINTY_FRAC = 0.33

# Reference outdoor 24-hr standards (shown in UI for context)
WHO_PM25_24H = 15.0
CPCB_PM25_24H = 60.0


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def inversion_trapping_factor(pbl_height_m: float) -> float:
    """Lower winter boundary layer height traps local street emissions."""
    safe_pbl = max(float(pbl_height_m), 140.0)
    return clamp((800.0 / safe_pbl) ** 0.55, 0.65, 2.25)


def compute_edge_air_risk(
    highway: str,
    bearing_deg: float,
    env: dict[str, Any],
) -> tuple[float, float, float, bool, str]:
    """Return (mu_pm25, sigma_pm25, mu_pm10, high_uncertainty, canyon_tag)."""
    base_pm25 = max(3.0, float(env.get("pm2_5", 35.0)))
    base_pm10 = max(base_pm25, float(env.get("pm10", base_pm25 * 1.8)))
    wind_kmh = max(0.0, float(env.get("wind_speed_10m", 7.0)))
    wind_ms = wind_kmh / 3.6
    wind_dir = float(env.get("wind_direction_10m", 90.0)) % 360.0
    pbl_m = float(env.get("boundary_layer_height", 600.0))
    staleness_min = max(0.0, float(env.get("staleness_min", 0.0)))

    em_factor, canyon_strength, unc_base, _, _ = HIGHWAY_PROFILES.get(
        highway, DEFAULT_HW_PROFILE
    )
    trapping = inversion_trapping_factor(pbl_m)

    # Acute angle between wind axis and road axis (0 = parallel, 90 = crosswind)
    diff = abs((wind_dir - bearing_deg) % 180.0)
    theta_deg = min(diff, 180.0 - diff)
    theta_rad = math.radians(theta_deg)
    cos_t = math.cos(theta_rad)
    sin_t = math.sin(theta_rad)

    if wind_ms < 1.0:
        canyon_mod = 1.24
        canyon_tag = "stagnant"
    else:
        w_flush = min(wind_ms / 4.0, 1.0)
        w_trap = min(wind_ms / 3.0, 1.0)
        flush_term = 0.28 * cos_t * w_flush
        trap_term = 0.34 * sin_t * canyon_strength * w_trap
        canyon_mod = clamp(1.0 + trap_term - flush_term, 0.72, 1.38)
        if canyon_mod <= 0.90:
            canyon_tag = "flushed"
        elif canyon_mod >= 1.12 and em_factor >= 0.70:
            canyon_tag = "trapped"
        else:
            canyon_tag = "neutral"

    # Background share + wind/inversion-modulated local traffic increment
    pm25_mu = max(4.0, base_pm25 * 0.62 + base_pm25 * 0.35 * em_factor * trapping * canyon_mod)
    pm10_ratio = clamp(base_pm10 / base_pm25, 1.2, 3.2)
    # Coarse road dust rises a bit more sharply along arterials
    pm10_mu = pm25_mu * (pm10_ratio + 0.08 * em_factor)

    staleness_pen = min(0.32, max(0.0, staleness_min - 60.0) / 360.0)
    inversion_pen = 0.07 if pbl_m < 350.0 else 0.0
    sigma_frac = unc_base + staleness_pen + inversion_pen
    pm25_sigma = pm25_mu * sigma_frac
    high_unc = sigma_frac >= HIGH_UNCERTAINTY_FRAC

    return (pm25_mu, pm25_sigma, pm10_mu, high_unc, canyon_tag)


def compute_deposition_split(
    pm25_ug: float,
    pm10_ug: float,
    ve_l_min: float,
    base_nasal_frac: float,
) -> tuple[float, float, float]:
    """Illustrative ICRP-inspired airway deposition proxy (not clinical).

    Higher ventilation shifts breathing from nasal to oral/mixed, lowering upper
    airway scrubbing and letting more fine PM2.5 penetrate deep alveolar tissue.

    Returns (upper_airway_ug, tracheobronchial_ug, deep_alveolar_ug).
    """
    oral_shift = clamp((ve_l_min - 12.0) / 45.0, 0.0, 1.0)
    eff_nasal = max(0.10, base_nasal_frac * (1.0 - 0.55 * oral_shift))

    # Coarse PM10 fraction (pm10 - pm25) is mostly scrubbed in nose/throat
    coarse_ug = max(0.0, pm10_ug - pm25_ug)
    upper_coarse = coarse_ug * (0.68 + 0.22 * eff_nasal)
    bronchial_coarse = coarse_ug * (0.14 - 0.05 * eff_nasal)

    # Fine PM2.5 penetrates deeper as breathing becomes faster/oral
    upper_fine = pm25_ug * (0.12 + 0.14 * eff_nasal)
    bronchial_fine = pm25_ug * (0.10 + 0.04 * (1.0 - eff_nasal))
    deep_fine = pm25_ug * (0.24 + 0.22 * (1.0 - eff_nasal))

    return (
        upper_coarse + upper_fine,
        bronchial_coarse + bronchial_fine,
        deep_fine,
    )


def evaluate_edge_traversal(
    len_m: float,
    grade_pct: float,
    to_is_signal: bool,
    highway: str,
    mu_pm25: float,
    sigma_pm25: float,
    mu_pm10: float,
    activity: str,
    cautious_mode: bool,
) -> tuple[float, float, float, float, float, float, float, float]:
    """Evaluate traversing one directed edge.

    Returns:
      (time_s, dose_ug, eff_pm25, ve_l_min, wait_s, upper_ug, bronchial_ug, deep_ug)
    """
    base_spd, base_ve, base_nasal, up_k, down_k, _ = ACTIVITY_PROFILES[activity]
    _, _, _, sig_boost, _ = HIGHWAY_PROFILES.get(highway, DEFAULT_HW_PROFILE)

    if grade_pct > 0.0:
        speed_ms = max(0.55, base_spd / (1.0 + 0.095 * grade_pct))
        ve_l_min = base_ve * (1.0 + up_k * grade_pct)
    else:
        speed_ms = min(base_spd * 1.18, base_spd * (1.0 - 0.025 * grade_pct))
        min_mult = 0.68 if activity == "cycle" else 0.76
        ve_l_min = base_ve * max(min_mult, 1.0 + down_k * grade_pct)

    move_s = len_m / speed_ms
    eff_pm25 = mu_pm25 + (Z_P90 * sigma_pm25 if cautious_mode else 0.0)
    scale_p90 = eff_pm25 / max(mu_pm25, 1e-6)
    eff_pm10 = mu_pm10 * scale_p90

    move_air_m3 = (ve_l_min / 1000.0) * (move_s / 60.0)
    move_pm25_ug = eff_pm25 * move_air_m3
    move_pm10_ug = eff_pm10 * move_air_m3

    wait_s = 0.0
    idle_pm25_ug = 0.0
    idle_pm10_ug = 0.0
    if to_is_signal:
        base_wait = SIGNAL_WAIT_S.get(highway, DEFAULT_SIGNAL_WAIT_S)
        wait_s = base_wait * (0.85 if activity in ("stroll", "walk", "jog") else 1.15)
        idle_ve = max(10.5, base_ve * 0.60)
        idle_air_m3 = (idle_ve / 1000.0) * (wait_s / 60.0)
        idle_pm25_ug = (eff_pm25 * sig_boost) * idle_air_m3
        idle_pm10_ug = (eff_pm10 * sig_boost) * idle_air_m3

    total_s = move_s + wait_s
    total_pm25_ug = move_pm25_ug + idle_pm25_ug
    total_pm10_ug = move_pm10_ug + idle_pm10_ug

    upper_ug, bronchial_ug, deep_ug = compute_deposition_split(
        total_pm25_ug, total_pm10_ug, ve_l_min, base_nasal
    )
    return (
        total_s,
        total_pm25_ug,
        eff_pm25,
        ve_l_min,
        wait_s,
        upper_ug,
        bronchial_ug,
        deep_ug,
    )


def build_segment_note(
    highway: str,
    name: str,
    grade_pct: float,
    ve_l_min: float,
    wait_s: float,
    canyon_tag: str,
    high_uncertainty: bool,
) -> str:
    """Short plain-English cue displayed beneath the animated dual-lung card."""
    _, _, _, _, hw_label = HIGHWAY_PROFILES.get(highway, DEFAULT_HW_PROFILE)
    road = name if name else hw_label
    parts: list[str] = []

    if grade_pct >= 2.0:
        parts.append(f"Uphill (+{grade_pct:.1f}%) lifts breathing to {ve_l_min:.0f} L/min")
    elif grade_pct <= -2.0:
        parts.append(f"Downhill ({grade_pct:.1f}%) eases breathing to {ve_l_min:.0f} L/min")
    else:
        parts.append(f"Flat grade (~{ve_l_min:.0f} L/min)")

    if wait_s > 0.0:
        parts.append(f"traffic-signal idle (~{wait_s:.0f}s) beside exhaust")

    if canyon_tag == "trapped":
        parts.append("crosswind traps street-canyon haze")
    elif canyon_tag == "stagnant":
        parts.append("calm winter air slows dispersion")
    elif canyon_tag == "flushed":
        parts.append("parallel breeze helps flush corridor")

    if high_uncertainty:
        parts.append("higher estimate uncertainty (dashed)")

    return f"{road}: " + "; ".join(parts) + "."


def min_cost_bounds(activity: str, min_pm25: float) -> tuple[float, float]:
    """Admissible per-meter lower bounds (min_time_s_per_m, min_dose_ug_per_m) for A*."""
    base_spd, base_ve, _, _, _, _ = ACTIVITY_PROFILES[activity]
    max_speed = base_spd * 1.18
    min_time_per_m = 1.0 / max_speed
    min_ve = base_ve * (0.68 if activity == "cycle" else 0.76)
    min_dose_per_m = max(0.0, min_pm25) * (min_ve / 60000.0) * min_time_per_m
    return (min_time_per_m, min_dose_per_m)