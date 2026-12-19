import { InfoTip } from "./InfoTip";
interface ElevationProfileProps {
  points: { dist_m: number; elev_m: number }[];
  accent: string;
  elevGainM: number;
  progressDistM: number | null;
}

export function ElevationProfile({
  points,
  accent,
  elevGainM,
  progressDistM,
}: ElevationProfileProps) {
  if (points.length < 2) return null;

  const width = 340;
  const height = 84;
  const padL = 32;
  const padR = 10;
  const padT = 10;
  const padB = 20;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxD = Math.max(points[points.length - 1].dist_m, 1);
  const minE = Math.min(...points.map((p) => p.elev_m));
  const maxE = Math.max(...points.map((p) => p.elev_m));
  const spanE = Math.max(maxE - minE, 8);

  const line = points
    .map((p) => {
      const x = padL + (p.dist_m / maxD) * plotW;
      const y = padT + plotH - ((p.elev_m - minE) / spanE) * plotH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const area = `${padL},${padT + plotH} ${line} ${padL + plotW},${padT + plotH}`;
  const markerX =
    progressDistM !== null
      ? padL + Math.min(1, Math.max(0, progressDistM / maxD)) * plotW
      : null;

  return (
    <section className="card card-compact">
      <div className="card-head">
        <h3>Terrain Elevation (DEM) {" "}<InfoTip align="center" text="Shows hills along this route. Uphill climbs make you breathe harder, pulling more street exhaust into your lungs than flat stretches." /></h3>
        <span className="pill-muted">+{elevGainM.toFixed(1)} m climb</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart-svg" aria-label="Route elevation profile">
        <polygon points={area} fill={accent} fillOpacity="0.16" />
        <polyline points={line} fill="none" stroke={accent} strokeWidth="2" />
        {markerX !== null && (
          <line x1={markerX} y1={padT} x2={markerX} y2={padT + plotH} stroke="#F5EFE6" strokeWidth="1.5" strokeDasharray="3 3" />
        )}
        <text x={padL - 4} y={padT + 8} textAnchor="end" fontSize="8" fill="#A7A098">
          {Math.round(maxE)}m
        </text>
        <text x={padL - 4} y={padT + plotH} textAnchor="end" fontSize="8" fill="#A7A098">
          {Math.round(minE)}m
        </text>
        <text x={padL} y={height - 5} textAnchor="start" fontSize="8" fill="#A7A098">
          0 km
        </text>
        <text x={padL + plotW} y={height - 5} textAnchor="end" fontSize="8" fill="#A7A098">
          {(maxD / 1000).toFixed(1)} km
        </text>
      </svg>
    </section>
  );
}