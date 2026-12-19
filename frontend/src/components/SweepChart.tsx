import type { SweepResponse } from "../types";
import { InfoTip } from "./InfoTip";

interface SweepChartProps {
  sweep: SweepResponse;
  selectedHour: number;
  onSelectHour: (hour: number) => void;
}

function formatIstHour(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 16);
  return d.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  });
}

export function SweepChart({ sweep, selectedHour, onSelectHour }: SweepChartProps) {
  const windows = sweep.windows;
  if (!windows.length) return null;

  const width = 340;
  const height = 148;
  const padL = 28;
  const padR = 28;
  const padT = 16;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxDose = Math.max(...windows.map((w) => w.fastest_dose_ug), 10) * 1.12;
  const maxPbl = Math.max(...windows.map((w) => w.boundary_layer_height), 400) * 1.12;
  const stepX = plotW / Math.max(windows.length, 1);

  const pblPoints = windows
    .map((w, i) => {
      const x = padL + i * stepX + stepX / 2;
      const y = padT + plotH - (w.boundary_layer_height / maxPbl) * plotH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const minPbl = Math.min(...windows.map((w) => w.boundary_layer_height));
  const best = windows[sweep.recommended_hour_offset] || windows[0];

  return (
    <section className="card">
      <div className="card-head">
        <h3>12-Hr Departure Sweep {" "}<InfoTip align="center" text="Best time to leave: compares your trip's estimated dust dose for each of the next 12 hours as pollution, wind, and air ceiling height shift. Tap any bar to preview that hour." /></h3>
        <span className="pill-lavender">
          Best: +{best.hour_offset}h ({formatIstHour(best.time_iso)} IST)
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart-svg" role="img" aria-label="12 hour dose and boundary layer chart">
        {/* Baseline */}
        <line x1={padL} y1={padT + plotH} x2={width - padR} y2={padT + plotH} stroke="#2F2F38" strokeWidth="1" />
        {/* Dose bars */}
        {windows.map((w, i) => {
          const x = padL + i * stepX + 3;
          const bw = Math.max(8, stepX - 6);
          const bh = (w.cleanest_dose_ug / maxDose) * plotH;
          const y = padT + plotH - bh;
          const isSelected = w.hour_offset === selectedHour;
          const isBest = w.hour_offset === sweep.recommended_hour_offset;
          const fill = isSelected ? "#88C09B" : isBest ? "#5B8E71" : "#3A4440";
          return (
            <g
              key={w.hour_offset}
              className="sweep-bar"
              onClick={() => onSelectHour(w.hour_offset)}
            >
              <rect x={x} y={padT} width={bw} height={plotH} fill="transparent" />
              <rect
                x={x}
                y={y}
                width={bw}
                height={Math.max(2, bh)}
                rx="3"
                fill={fill}
                stroke={isSelected ? "#F5EFE6" : isBest ? "#88C09B" : "none"}
                strokeWidth={isSelected ? 1.5 : 1}
              />
              {i % 2 === 0 && (
                <text
                  x={x + bw / 2}
                  y={height - 10}
                  textAnchor="middle"
                  fontSize="9"
                  fill={isSelected ? "#F5EFE6" : "#A7A098"}
                >
                  {formatIstHour(w.time_iso)}
                </text>
              )}
              <title>
                {`+${w.hour_offset}h (${formatIstHour(w.time_iso)} IST): Cleanest ${w.cleanest_dose_ug.toFixed(1)} µg | PBL ${w.boundary_layer_height.toFixed(0)} m | PM2.5 ${w.pm2_5.toFixed(1)}`}
              </title>
            </g>
          );
        })}
        {/* PBL inversion line */}
        <polyline
          points={pblPoints}
          fill="none"
          stroke="#9A86AD"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        {windows.map((w, i) => {
          const x = padL + i * stepX + stepX / 2;
          const y = padT + plotH - (w.boundary_layer_height / maxPbl) * plotH;
          return (
            <circle
              key={`p-${w.hour_offset}`}
              cx={x}
              cy={y}
              r={w.hour_offset === selectedHour ? 3.5 : 2}
              fill="#9A86AD"
            />
          );
        })}
        <text x={padL - 4} y={padT + 8} textAnchor="end" fontSize="8" fill="#88C09B">
          {Math.round(maxDose)}µg
        </text>
        <text x={width - padR + 4} y={padT + 8} textAnchor="start" fontSize="8" fill="#9A86AD">
          {Math.round(maxPbl)}m
        </text>
      </svg>
      <div className="sweep-legend">
        <span><i style={{ background: "#88C09B" }} /> Cleanest dose (click bar)</span>
        <span><i style={{ background: "#9A86AD" }} /> PBL height (min {Math.round(minPbl)} m)</span>
      </div>
      <p className="micro-note">
        {sweep.wait_vs_now_saved_pct > 0.5
          ? `Waiting until +${best.hour_offset}h (${formatIstHour(best.time_iso)} IST) lowers modeled dose by ${sweep.wait_vs_now_saved_pct.toFixed(1)}% (−${sweep.wait_vs_now_saved_ug.toFixed(1)} µg).`
          : "Current hour is already near the lowest modeled dose in the next 12 hours."}
      </p>
    </section>
  );
}