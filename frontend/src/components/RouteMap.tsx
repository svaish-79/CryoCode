import { useEffect, useRef } from "react";
import L from "leaflet";
import { createTravelerIcon } from "./travelerIcon";
import type { ActivityMode, Landmark, RouteId, RouteResponse } from "../types";

interface RouteMapProps {
  center: [number, number];
  landmarks: Landmark[];
  routeData: RouteResponse | null;
  selectedRoute: RouteId;
  onSelectRoute: (id: RouteId) => void;
  activeSegIndex: number | null;
  activity: ActivityMode;
  isPlaying: boolean;
  pickMode: "origin" | "dest" | null;
  onMapPick: (lat: number, lon: number) => void;
}

const ROUTE_COLORS: Record<RouteId, string> = {
  fastest: "#DFB858",
  balanced: "#529BFF",
  cleanest: "#4ADE80",
};

export function RouteMap({
  center,
  landmarks,
  routeData,
  selectedRoute,
  onSelectRoute,
  activeSegIndex,
  activity,
  isPlaying,
  pickMode,
  onMapPick,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layersRef = useRef<L.LayerGroup | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const prevPosRef = useRef<[number, number] | null>(null);
  const lastRouteKeyRef = useRef<string>("");
  const facingRef = useRef<"left" | "right">("right");
  const rafRef = useRef<number | null>(null);
  const pickModeRef = useRef(pickMode);
  const onMapPickRef = useRef(onMapPick);

  pickModeRef.current = pickMode;
  onMapPickRef.current = onMapPick;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center,
      zoom: 14,
      zoomControl: true,
    });

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    map.on("click", (evt: L.LeafletMouseEvent) => {
      if (pickModeRef.current) {
        onMapPickRef.current(evt.latlng.lat, evt.latlng.lng);
      }
    });

    layersRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      map.remove();
      mapRef.current = null;
      layersRef.current = null;
      markerRef.current = null;
      prevPosRef.current = null;
    };
  }, [center]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layersRef.current;
    if (!map || !group) return;

    group.clearLayers();

    // Subtle landmark pins
    for (const lm of landmarks) {
      L.circleMarker([lm.lat, lm.lon], {
        radius: 4,
        color: "#F5EFE6",
        weight: 1,
        fillColor: "#9A86AD",
        fillOpacity: 0.7,
      })
        .bindTooltip(lm.label, { direction: "top", offset: [0, -6] })
        .addTo(group);
    }

    if (!routeData) return;

    // Draw unselected routes wider underneath so shared roads stay visually distinct
    const order: RouteId[] = (["fastest", "balanced", "cleanest"] as RouteId[]).filter(
      (id) => id !== selectedRoute
    );
    order.push(selectedRoute);

    for (const id of order) {
      const route = routeData.routes[id];
      const isSelected = id === selectedRoute;
      if (isSelected) {
        L.polyline(route.coordinates, {
          color: "#16161A",
          weight: 7,
          opacity: 1,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);
        const core = L.polyline(route.coordinates, {
          color: ROUTE_COLORS[id],
          weight: 4.2,
          opacity: 1,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);
        core.on("click", () => onSelectRoute(id));
      } else {
        const line = L.polyline(route.coordinates, {
          color: ROUTE_COLORS[id],
          weight: 8,
          opacity: 1,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);
        line.on("click", () => onSelectRoute(id));
      }

      if (isSelected) {
        const segs = route.segments;
        for (let i = 0; i < segs.length; i++) {
          const s = segs[i];
          if (s.high_uncertainty) {
            const prev = i > 0 ? segs[i - 1] : null;
            const p0: [number, number] = prev
              ? [prev.lat, prev.lon]
              : [routeData.origin.lat, routeData.origin.lon];
            L.polyline([p0, [s.lat, s.lon]], {
              color: "#9A86AD",
              weight: 3.5,
              opacity: 1,
              dashArray: "6 6",
            })
              .bindTooltip(
                `Higher uncertainty: ${s.name} (PM₂.₅ ${s.pm25_mu}±${s.pm25_sigma})`
              )
              .addTo(group);
          }
          if (s.is_signal) {
            L.circleMarker([s.lat, s.lon], {
              radius: 5,
              color: "#16161A",
              weight: 1.5,
              fillColor: "#DFB858",
              fillOpacity: 1,
            })
              .bindTooltip(`Traffic signal wait (~${Math.round(s.wait_s)}s)`)
              .addTo(group);
          }
        }
      }
    }

    // Origin / destination markers
    L.circleMarker([routeData.origin.lat, routeData.origin.lon], {
      radius: 8,
      color: "#16161A",
      weight: 2,
      fillColor: "#F5EFE6",
      fillOpacity: 1,
    })
      .bindTooltip("Origin", { permanent: false, direction: "top" })
      .addTo(group);

    L.circleMarker([routeData.destination.lat, routeData.destination.lon], {
      radius: 8,
      color: "#16161A",
      weight: 2,
      fillColor: "#4ADE80",
      fillOpacity: 1,
    })
      .bindTooltip("Destination", { permanent: false, direction: "top" })
      .addTo(group);

    const bounds = L.latLngBounds(routeData.routes.cleanest.coordinates);
    bounds.extend(routeData.routes.fastest.coordinates);
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [48, 48] });
    }
  }, [landmarks, routeData, selectedRoute, onSelectRoute]);

  // Animated traveler marker (Walk / Run / Jog / Cycle)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routeData) {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      prevPosRef.current = null;
      return;
    }

    const segs = routeData.routes[selectedRoute].segments;
    const idx =
      activeSegIndex !== null && activeSegIndex >= 0 && activeSegIndex < segs.length
        ? activeSegIndex
        : segs.length > 0
        ? 0
        : -1;

    if (idx < 0) {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      return;
    }

    const s = segs[idx];
    const target: [number, number] = [s.lat, s.lon];
    const routeKey = `${selectedRoute}:${routeData.routes[selectedRoute].summary.distance_m}:${routeData.origin.lat},${routeData.origin.lon}:${routeData.destination.lat},${routeData.destination.lon}`;
    if (lastRouteKeyRef.current !== routeKey) {
      lastRouteKeyRef.current = routeKey;
      prevPosRef.current = null;
    }

    const start = prevPosRef.current ?? target;
    if (prevPosRef.current && Math.abs(target[1] - prevPosRef.current[1]) > 1e-6) {
      facingRef.current = target[1] < prevPosRef.current[1] ? "left" : "right";
    }

    const icon = createTravelerIcon(activity, selectedRoute, facingRef.current, isPlaying);

    if (!markerRef.current) {
      markerRef.current = L.marker(start, {
        icon,
        interactive: false,
        zIndexOffset: 900,
      }).addTo(map);
    } else {
      markerRef.current.setIcon(icon);
    }

    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }

    if (isPlaying && prevPosRef.current && (start[0] !== target[0] || start[1] !== target[1])) {
      const t0 = performance.now();
      const dur = activity === "cycle" ? 160 : activity === "jog" ? 230 : 360;
      const step = (now: number) => {
        const p = Math.min(1, (now - t0) / dur);
        markerRef.current?.setLatLng([
          start[0] + (target[0] - start[0]) * p,
          start[1] + (target[1] - start[1]) * p,
        ]);
        if (p < 1) {
          rafRef.current = requestAnimationFrame(step);
        } else {
          rafRef.current = null;
        }
      };
      rafRef.current = requestAnimationFrame(step);
    } else {
      markerRef.current.setLatLng(target);
    }

    prevPosRef.current = target;
  }, [activeSegIndex, routeData, selectedRoute, activity, isPlaying]);

  return (
    <div className="map-wrap">
      <div
        ref={containerRef}
        className={`map-canvas ${pickMode ? "pick-cursor" : ""}`}
      />
      {pickMode && (
        <div className="map-banner">
          Click anywhere on the map to set <strong>{pickMode === "origin" ? "Origin" : "Destination"}</strong>
        </div>
      )}
      <div className="map-legend">
        <span><i style={{ background: "#4ADE80" }} /> Cleanest</span>
        <span><i style={{ background: "#529BFF" }} /> Balanced</span>
        <span><i style={{ background: "#DFB858" }} /> Fastest</span>
        <span><i className="dash-key" /> High uncertainty</span>
      </div>
    </div>
  );
}
