export type ActivityMode = "stroll" | "walk" | "jog" | "cycle";
export type RouteId = "fastest" | "balanced" | "cleanest";

export interface Landmark {
  id: string;
  label: string;
  node: number;
  lat: number;
  lon: number;
  snap_m: number;
}

export interface EnvSnapshot {
  time_iso: string;
  pm2_5: number;
  pm10: number;
  nitrogen_dioxide?: number;
  wind_speed_10m: number;
  wind_direction_10m: number;
  boundary_layer_height: number;
  temperature_2m: number;
  relative_humidity_2m: number;
  staleness_min?: number;
}

export interface CorridorMeta {
  corridor_id: string;
  name: string;
  bbox: number[];
  center: [number, number];
  node_count: number;
  edge_count: number;
  signal_count: number;
  landmarks: Landmark[];
  baked_at: string;
  sources: Record<string, string>;
  data_source: string;
  fetched_at: string;
  staleness_min: number;
  current: EnvSnapshot;
}

export interface DepositionUg {
  upper_airway: number;
  tracheobronchial: number;
  deep_alveolar: number;
}

export interface RouteSummary {
  distance_m: number;
  time_s: number;
  time_min: number;
  dose_ug: number;
  avg_pm25: number;
  elev_gain_m: number;
  peak_ve_l_min: number;
  signal_stops: number;
  high_uncertainty_pct: number;
  deposition_ug: DepositionUg;
}

export interface RouteSegment {
  edge_id: number;
  name: string;
  highway: string;
  len_m: number;
  cum_dist_m: number;
  time_s: number;
  cum_time_s: number;
  dose_ug: number;
  cum_dose_ug: number;
  grade_pct: number;
  ve_l_min: number;
  pm25_mu: number;
  pm25_sigma: number;
  pm25_eff: number;
  pm10_mu: number;
  is_signal: boolean;
  wait_s: number;
  canyon_tag: string;
  high_uncertainty: boolean;
  upper_ug: number;
  bronchial_ug: number;
  deep_ug: number;
  lat: number;
  lon: number;
  note: string;
}

export interface RouteOption {
  id: RouteId;
  summary: RouteSummary;
  coordinates: [number, number][];
  elevation_profile: { dist_m: number; elev_m: number }[];
  segments: RouteSegment[];
}

export interface RouteResponse {
  corridor_id: string;
  activity: ActivityMode;
  activity_label: string;
  cautious_mode: boolean;
  max_detour_min: number;
  origin: { node: number; lat: number; lon: number };
  destination: { node: number; lat: number; lon: number };
  environment: EnvSnapshot;
  comparison: {
    dose_saved_ug: number;
    dose_saved_pct: number;
    extra_time_min: number;
    who_pm25_24h: number;
    cpcb_pm25_24h: number;
  };
  routes: Record<RouteId, RouteOption>;
  disclaimer: string;
  hour_offset: number;
  data_source: string;
  fetched_at: string;
  sources: Record<string, string>;
}

export interface SweepWindow {
  hour_offset: number;
  time_iso: string;
  pm2_5: number;
  boundary_layer_height: number;
  wind_speed_10m: number;
  fastest_dose_ug: number;
  cleanest_dose_ug: number;
  fastest_time_min: number;
  cleanest_time_min: number;
  saved_pct: number;
}

export interface SweepResponse {
  corridor_id: string;
  activity: ActivityMode;
  cautious_mode: boolean;
  windows: SweepWindow[];
  recommended_hour_offset: number;
  recommended_time_iso: string;
  wait_vs_now_saved_ug: number;
  wait_vs_now_saved_pct: number;
  data_source: string;
  fetched_at: string;
  staleness_min: number;
}

export interface WatchItem {
  PK: string;
  corridor_id: string;
  origin_node: string | { lat: number; lon: number };
  dest_node: string | { lat: number; lon: number };
  activity: ActivityMode;
  cautious_mode: boolean;
  threshold_ug: number;
  email_hint: string;
  created_at: string;
}

export type EndpointRef = string | { lat: number; lon: number };
export interface SearchResult {
  label: string;
  kind: "landmark" | "street" | "osm";
  landmark_id?: string;
  lat: number;
  lon: number;
  subtitle: string;
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
  external_used: boolean;
  corridor_stats?: { landmarks: number; streets: number };
  note?: string;
}
