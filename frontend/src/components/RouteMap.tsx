import { useEffect, useRef } from "react";
import L from "leaflet";
import type { Landmark, RouteId, RouteResponse } from "../types";

interface RouteMapProps {
  center: [number, number];
  landmarks: Landmark[];
  routeData: RouteResponse | null;
  selectedRoute: RouteId;
  onSelectRoute: (id: RouteId) => void;
  activeSegIndex: number | null;
  pickMode: "origin" | "dest" | null;
  onMapPick: (lat: number, lon: number) => void;
}

const ROUTE_COLORS: Record<RouteId, string> = {
  fastest: "#DFB858",
  balanced: "#7FA6C4",
  cleanest: "#88C09B",
};

export function RouteMap({
  center,
  landmarks,
  routeData,
  selectedRoute,
  onSelectRoute,
  activeSegIndex,
  pickMode,
  onMapPick,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layersRef = useRef<L.LayerGroup | null>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);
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
      map.remove();
      mapRef.current = null;
      layersRef.current = null;
      markerRef.current = null;
    };
  }, [center]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layersRef.current;
    if (!map || !group) return;

    group.clearLayers();
    markerRef.current = null;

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

    const order: RouteId[] = (["fastest", "balanced", "cleanest"] as RouteId[]).filter(
      (id) => id !== selectedRoute
    );
    order.push(selectedRoute);

    for (const id of order) {
      const route = routeData.routes[id];
      const isSelected = id === selectedRoute;
      const line = L.polyline(route.coordinates, {
        color: ROUTE_COLORS[id],
        weight: isSelected ? 6 : 3.5,
        opacity: isSelected ? 0.95 : 0.45,
        lineCap: "round",
        lineJoin: "round",
      }).addTo(group);
      line.on("click", () => onSelectRoute(id));

      // Draw dashed high-uncertainty markers on the active route
      if (isSelected) {
        const segs = route.segments;
        for (let i = 0; i < segs.length; i++) {
          const s = segs[i];
          if (s.high_uncertainty) {
            const prev = i > 0 ? segs[i - 1] : null;
            const p0: [number, number] = prev ? [prev.lat, prev.lon] : [routeData.origin.lat, routeData.origin.lon];
            L.polyline([p0, [s.lat, s.lon]], {
              color: "#9A86AD",
              weight: 3.5,
              opacity: 0.95,
              dashArray: "6 6",
            })
              .bindTooltip(`Higher uncertainty: ${s.name} (PMâ‚‚.â‚… ${s.pm25_mu}Â±${s.pm25_sigma})`)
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
      fillColor: "#88C09B",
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

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routeData) return;
    const segs = routeData.routes[selectedRoute].segments;
    if (activeSegIndex === null || activeSegIndex < 0 || activeSegIndex >= segs.length) {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      return;
    }
    const s = segs[activeSegIndex];
    if (!markerRef.current) {
      markerRef.current = L.circleMarker([s.lat, s.lon], {
        radius: 8,
        color: "#F5EFE6",
        weight: 2.5,
        fillColor: "#9A86AD",
        fillOpacity: 1,
      }).addTo(map);
    } else {
      markerRef.current.setLatLng([s.lat, s.lon]);
    }
  }, [activeSegIndex, routeData, selectedRoute]);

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
        <span><i style={{ background: "#88C09B" }} /> Cleanest</span>
        <span><i style={{ background: "#7FA6C4" }} /> Balanced</span>
        <span><i style={{ background: "#DFB858" }} /> Fastest</span>
        <span><i className="dash-key" /> High uncertainty</span>
      </div>
    </div>
  );
}