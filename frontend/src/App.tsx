import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUpDown, Bell, Pause, Play, ShieldAlert, Wind } from "lucide-react";
import { createWatch, fetchCorridors, fetchRoute, fetchSweep } from "./api";
import { ElevationProfile } from "./components/ElevationProfile";
import { InfoTip } from "./components/InfoTip";
import { LungCard } from "./components/LungCard";
import { PlaceSearchInput } from "./components/PlaceSearchInput";
import { RouteMap } from "./components/RouteMap";
import { SweepChart } from "./components/SweepChart";
import type {
  ActivityMode,
  CorridorMeta,
  EndpointRef,
  RouteId,
  RouteResponse,
  SweepResponse,
} from "./types";

const ACTIVITIES: { id: ActivityMode; label: string }[] = [
  { id: "walk", label: "Walk" },
  { id: "jog", label: "Run / Jog" },
  { id: "cycle", label: "Cycle" },
];

const REPLAY_INTERVAL_MS: Record<ActivityMode, number> = {
  stroll: 480,
  walk: 380,
  jog: 240,
  cycle: 170,
};


const ROUTE_COLORS: Record<RouteId, string> = {
  cleanest: "#4ADE80",
  balanced: "#529BFF",
  fastest: "#DFB858",
};

const ROUTE_LABELS: Record<RouteId, string> = {
  cleanest: "Cleanest",
  balanced: "Balanced",
  fastest: "Fastest",
};

export default function App() {
  const [corridor, setCorridor] = useState<CorridorMeta | null>(null);
  const [origin, setOrigin] = useState<EndpointRef>("brigade_road");
  const [dest, setDest] = useState<EndpointRef>("indiranagar_metro");
  const [originLabel, setOriginLabel] = useState<string>("Brigade Road");
  const [destLabel, setDestLabel] = useState<string>("Indiranagar Metro");
  const [activity, setActivity] = useState<ActivityMode>("jog");
  const [maxDetour, setMaxDetour] = useState<number>(6);
  const [cautiousMode, setCautiousMode] = useState<boolean>(false);
  const [hourOffset, setHourOffset] = useState<number>(0);

  const [routeData, setRouteData] = useState<RouteResponse | null>(null);
  const [sweepData, setSweepData] = useState<SweepResponse | null>(null);
  const [selectedRoute, setSelectedRoute] = useState<RouteId>("cleanest");

  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string>("");

  const [pickMode, setPickMode] = useState<"origin" | "dest" | null>(null);

  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [segIdx, setSegIdx] = useState<number | null>(null);
  const playTimerRef = useRef<number | null>(null);

  const [watchOpen, setWatchOpen] = useState<boolean>(false);
  const [watchThreshold, setWatchThreshold] = useState<number>(35);
  const [watchEmail, setWatchEmail] = useState<string>("");
  const [watchMsg, setWatchMsg] = useState<string>("");

  useEffect(() => {
    let alive = true;
    fetchCorridors()
      .then((list) => {
        if (!alive || !list.length) return;
        const c = list[0];
        setCorridor(c);
        const origLm = c.landmarks.find((l) => l.id === "brigade_road");
        const destLm = c.landmarks.find((l) => l.id === "indiranagar_metro");
        if (origLm) setOriginLabel(origLm.label);
        if (destLm) setDestLabel(destLm.label);
      })
      .catch((err) => {
        if (alive) setError(`Could not reach LungLedger API: ${err.message}`);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!corridor) return;
    let alive = true;
    setLoading(true);
    setError("");
    setIsPlaying(false);
    setSegIdx(null);

    fetchRoute({
      corridor_id: corridor.corridor_id,
      origin,
      dest,
      activity,
      max_detour_min: maxDetour,
      cautious_mode: cautiousMode,
      hour_offset: hourOffset,
    })
      .then((res) => {
        if (alive) setRouteData(res);
      })
      .catch((err) => {
        if (alive) setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [corridor, origin, dest, activity, maxDetour, cautiousMode, hourOffset]);

  useEffect(() => {
    if (!corridor) return;
    let alive = true;
    fetchSweep({
      corridor_id: corridor.corridor_id,
      origin,
      dest,
      activity,
      max_detour_min: maxDetour,
      cautious_mode: cautiousMode,
    })
      .then((res) => {
        if (alive) setSweepData(res);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [corridor, origin, dest, activity, maxDetour, cautiousMode]);

  useEffect(() => {
    if (!isPlaying || !routeData) {
      if (playTimerRef.current !== null) {
        window.clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
      return;
    }
    const segCount = routeData.routes[selectedRoute].segments.length;
    if (segCount === 0) {
      setIsPlaying(false);
      return;
    }
    playTimerRef.current = window.setInterval(() => {
      setSegIdx((prev) => {
        const next = prev === null ? 0 : prev + 1;
        if (next >= segCount) {
          setIsPlaying(false);
          return segCount - 1;
        }
        return next;
      });
    }, REPLAY_INTERVAL_MS[activity]);
    return () => {
      if (playTimerRef.current !== null) {
        window.clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
    };
  }, [isPlaying, routeData, selectedRoute, activity]);

  const handleMapPick = useCallback(
    (lat: number, lon: number) => {
      const pinText = `Map pin (${lat.toFixed(4)}, ${lon.toFixed(4)})`;
      if (pickMode === "origin") {
        setOrigin({ lat, lon });
        setOriginLabel(pinText);
      }
      if (pickMode === "dest") {
        setDest({ lat, lon });
        setDestLabel(pinText);
      }
      setPickMode(null);
    },
    [pickMode]
  );

  const handleSwap = () => {
    setOrigin(dest);
    setDest(origin);
    setOriginLabel(destLabel);
    setDestLabel(originLabel);
  };

  const handleSaveWatch = async (evt: React.FormEvent) => {
    evt.preventDefault();
    if (!corridor) return;
    setWatchMsg("");
    try {
      const res = await createWatch({
        corridor_id: corridor.corridor_id,
        origin,
        dest,
        activity,
        cautious_mode: cautiousMode,
        threshold_ug: watchThreshold,
        email: watchEmail,
      });
      setWatchMsg(`Saved (${res.watch_id}): alerts at >= ${res.threshold_ug} µg.`);
    } catch (err) {
      setWatchMsg(err instanceof Error ? err.message : "Failed to save watch.");
    }
  };

  const activeRoute = routeData ? routeData.routes[selectedRoute] : null;
  const activeSegments = activeRoute?.segments || [];
  const activeSeg = segIdx !== null && segIdx < activeSegments.length ? activeSegments[segIdx] : null;
  const env = routeData?.environment || corridor?.current;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <header className="brand-row">
          <div>
            <h1 className="brand-title">
              <Wind size={20} color="#88C09B" /> LungLedger
            </h1>
            <p className="brand-sub">Bengaluru inhaled-dose routing</p>
          </div>
          <span className="source-pill">
            {routeData?.data_source === "dynamodb_live"
              ? "AWS Live"
              : routeData?.data_source === "local_live_open_meteo"
              ? "Live Open-Meteo"
              : "Connecting..."}
          </span>
        </header>

        {env && (
          <div className="env-strip">
            <div className="env-tile">
              <span className="env-label">
                Fine dust
                <InfoTip
                  align="left"
                  text="PM₂.₅: tiny soot and exhaust specks that slip deep into your lungs. Lower is cleaner (WHO 24-hr guide: 15 µg/m³; India outdoor limit: 60 µg/m³)."
                />
              </span>
              <strong>{env.pm2_5.toFixed(1)} µg/m³</strong>
            </div>
            <div className="env-tile">
              <span className="env-label">
                Air ceiling
                <InfoTip
                  align="center"
                  text="PBL height: how high air can rise and clear out pollution. When it drops low (night/early morning), exhaust gets trapped near street level."
                />
              </span>
              <strong>{Math.round(env.boundary_layer_height)} m</strong>
            </div>
            <div className="env-tile">
              <span className="env-label">
                Wind
                <InfoTip
                  align="right"
                  text="Stronger wind blows street exhaust away faster instead of letting it pool at busy traffic signals."
                />
              </span>
              <strong>{env.wind_speed_10m.toFixed(1)} km/h</strong>
            </div>
          </div>
        )}

        <section className="card">
          <div className="field-row">
            <div className="field-label">
              <label htmlFor="origin-search">Origin</label>
              <button
                type="button"
                className="swap-link"
                onClick={handleSwap}
                title="Swap origin and destination"
              >
                <ArrowUpDown size={11} /> Swap
              </button>
            </div>
            <PlaceSearchInput
              id="origin-search"
              displayValue={originLabel}
              landmarks={corridor?.landmarks || []}
              pickActive={pickMode === "origin"}
              pickTitle="Pick origin on map"
              onTogglePick={() => setPickMode(pickMode === "origin" ? null : "origin")}
              onSelect={(ref, label) => {
                setOrigin(ref);
                setOriginLabel(label);
              }}
            />
          </div>

          <div className="field-row">
            <label className="field-label" htmlFor="dest-search">
              Destination
            </label>
            <PlaceSearchInput
              id="dest-search"
              displayValue={destLabel}
              landmarks={corridor?.landmarks || []}
              pickActive={pickMode === "dest"}
              pickTitle="Pick destination on map"
              onTogglePick={() => setPickMode(pickMode === "dest" ? null : "dest")}
              onSelect={(ref, label) => {
                setDest(ref);
                setDestLabel(label);
              }}
            />
          </div>

          <div className="activity-grid">
            {ACTIVITIES.map((a) => (
              <button
                key={a.id}
                type="button"
                className={`chip-btn ${activity === a.id ? "active" : ""}`}
                onClick={() => setActivity(a.id)}
              >
                {a.label}
              </button>
            ))}
          </div>

          <div className="field-row">
            <div className="field-label">
              <span className="env-label">
                Max detour budget
                <InfoTip
                  align="left"
                  text="Maximum extra travel time you're willing to spend to stay on cleaner side streets."
                />
              </span>
              <strong>+{maxDetour} min</strong>
            </div>
            <input
              type="range"
              className="slider"
              min={0}
              max={15}
              step={1}
              value={maxDetour}
              onChange={(e) => setMaxDetour(Number(e.target.value))}
            />
          </div>

          <div className="toggle-row">
            <div>
              <strong style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <ShieldAlert size={13} color="#9A86AD" /> Extra-safe mode (P90)
                <InfoTip
                  align="left"
                  text="Plans using the higher 90th-percentile pollution estimate instead of the average — useful for asthma or sensitive lungs."
                />
              </strong>
              <small>Adds uncertainty buffer for asthma / sensitive lungs</small>
            </div>
            <button
              type="button"
              className={`toggle-btn ${cautiousMode ? "active" : ""}`}
              onClick={() => setCautiousMode((v) => !v)}
            >
              {cautiousMode ? "ON" : "OFF"}
            </button>
          </div>
        </section>

        {error && <div className="error-box">{error}</div>}

        {routeData && (
          <>
            <div className="saving-banner">
              {routeData.comparison.dose_saved_pct > 0.2 ? (
                <>
                  Cleanest cuts modeled PM₂.₅ dose by{" "}
                  <strong>{routeData.comparison.dose_saved_pct.toFixed(1)}%</strong> (−
                  {routeData.comparison.dose_saved_ug.toFixed(1)} µg) for +
                  {routeData.comparison.extra_time_min.toFixed(1)} extra min.
                </>
              ) : (
                <>Fastest path is already near the lowest modeled dose in this detour window.</>
              )}
              {loading && <span style={{ marginLeft: 6, color: "#B0A99F" }}>Updating...</span>}
            </div>

            <div className="route-tabs">
              {(["cleanest", "balanced", "fastest"] as RouteId[]).map((id) => {
                const sum = routeData.routes[id].summary;
                const isActive = selectedRoute === id;
                return (
                  <button
                    key={id}
                    type="button"
                    className={`route-tab ${isActive ? "active" : ""}`}
                    style={isActive ? { borderColor: ROUTE_COLORS[id] } : undefined}
                    onClick={() => {
                      setSelectedRoute(id);
                      setSegIdx(null);
                      setIsPlaying(false);
                    }}
                  >
                    <div className="route-tab-top">
                      <span className="route-dot" style={{ backgroundColor: ROUTE_COLORS[id] }} />
                      {ROUTE_LABELS[id]}
                    </div>
                    <strong>{sum.dose_ug.toFixed(1)} µg</strong>
                    <span>
                      {sum.time_min.toFixed(1)} min · {(sum.distance_m / 1000).toFixed(1)} km
                    </span>
                  </button>
                );
              })}
            </div>

            {activeSegments.length > 0 && (
              <section className="card card-compact">
                <div className="replay-bar">
                  <button
                    type="button"
                    className="primary-btn"
                    onClick={() => {
                      if (segIdx !== null && segIdx >= activeSegments.length - 1) {
                        setSegIdx(0);
                      }
                      setIsPlaying((v) => !v);
                    }}
                  >
                    {isPlaying ? <Pause size={13} /> : <Play size={13} />}
                    {isPlaying ? "Pause" : "Replay"}
                  </button>
                  <input
                    type="range"
                    className="slider"
                    min={0}
                    max={activeSegments.length - 1}
                    value={segIdx ?? 0}
                    onChange={(e) => {
                      setIsPlaying(false);
                      setSegIdx(Number(e.target.value));
                    }}
                  />
                  <span style={{ fontSize: 11, color: "#B0A99F", minWidth: 42, textAlign: "right" }}>
                    {segIdx !== null ? `${segIdx + 1}/${activeSegments.length}` : "0/" + activeSegments.length}
                  </span>
                </div>
              </section>
            )}

            <LungCard
              fastest={routeData.routes.fastest}
              cleanest={routeData.routes.cleanest}
              activeSegment={activeSeg}
              isPlaying={isPlaying}
            />

            {sweepData && (
              <SweepChart
                sweep={sweepData}
                selectedHour={hourOffset}
                onSelectHour={(h) => setHourOffset(h)}
              />
            )}

            {activeRoute && (
              <ElevationProfile
                points={activeRoute.elevation_profile}
                accent={ROUTE_COLORS[selectedRoute]}
                elevGainM={activeRoute.summary.elev_gain_m}
                progressDistM={activeSeg ? activeSeg.cum_dist_m : null}
              />
            )}


            <section className="card card-compact">
              <button
                type="button"
                className="secondary-btn"
                onClick={() => setWatchOpen((v) => !v)}
              >
                <Bell size={14} /> {watchOpen ? "Hide Alert Watch" : "Alert Me If Dose Spikes"}
              </button>
              {watchOpen && (
                <form className="watch-form" onSubmit={handleSaveWatch}>
                  <div className="field-row">
                    <label className="field-label" htmlFor="watch-th">
                      Alert threshold (µg PM₂.₅)
                    </label>
                    <input
                      id="watch-th"
                      type="number"
                      min={1}
                      max={500}
                      value={watchThreshold}
                      onChange={(e) => setWatchThreshold(Number(e.target.value))}
                    />
                  </div>
                  <div className="field-row">
                    <label className="field-label" htmlFor="watch-email">
                      Email hint (optional)
                    </label>
                    <input
                      id="watch-email"
                      type="email"
                      placeholder="you@example.com"
                      value={watchEmail}
                      onChange={(e) => setWatchEmail(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="primary-btn">
                    Save Commute Watch
                  </button>
                  {watchMsg && <div className="ok-box">{watchMsg}</div>}
                </form>
              )}
            </section>

            <p className="micro-note">{routeData.disclaimer}</p>
          </>
        )}
      </aside>

      <main className="map-wrap">
        <RouteMap
          center={corridor?.center || [12.9756, 77.6069]}
          landmarks={corridor?.landmarks || []}
          routeData={routeData}
          selectedRoute={selectedRoute}
          onSelectRoute={setSelectedRoute}
          activeSegIndex={segIdx}
          pickMode={pickMode}
          activity={activity}
          isPlaying={isPlaying}
          onMapPick={handleMapPick}
        />
      </main>
    </div>
  );
}