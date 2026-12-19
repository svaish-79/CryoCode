import type {
  ActivityMode,
  CorridorMeta,
  EndpointRef,
  RouteResponse,
  SearchResponse,
  SweepResponse,
  WatchItem,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof data.error === "string" ? data.error : `API error ${res.status}`);
  }
  return data as T;
}

export function getApiBase(): string {
  return API_BASE;
}

export async function fetchCorridors(): Promise<CorridorMeta[]> {
  const data = await requestJson<{ corridors: CorridorMeta[] }>("/corridors");
  return data.corridors;
}

export async function fetchRoute(params: {
  corridor_id: string;
  origin: EndpointRef;
  dest: EndpointRef;
  activity: ActivityMode;
  max_detour_min: number;
  cautious_mode: boolean;
  hour_offset: number;
}): Promise<RouteResponse> {
  return requestJson<RouteResponse>("/route", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function fetchSweep(params: {
  corridor_id: string;
  origin: EndpointRef;
  dest: EndpointRef;
  activity: ActivityMode;
  max_detour_min: number;
  cautious_mode: boolean;
}): Promise<SweepResponse> {
  return requestJson<SweepResponse>("/sweep", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function fetchWatches(): Promise<WatchItem[]> {
  const data = await requestJson<{ watches: WatchItem[] }>("/watches");
  return data.watches;
}

export async function createWatch(params: {
  corridor_id: string;
  origin: EndpointRef;
  dest: EndpointRef;
  activity: ActivityMode;
  cautious_mode: boolean;
  threshold_ug: number;
  email: string;
}): Promise<{ watch_id: string; status: string; threshold_ug: number; note: string }> {
  return requestJson("/watches", {
    method: "POST",
    body: JSON.stringify(params),
  });
}
export async function searchPlaces(
  query: string,
  external = false,
  limit = 8
): Promise<SearchResponse> {
  const qs = new URLSearchParams({
    q: query,
    limit: String(limit),
    external: external ? "1" : "0",
  });
  return requestJson<SearchResponse>(`/search?${qs.toString()}`);
}