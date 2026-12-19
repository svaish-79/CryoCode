import { useId } from "react";
import type { RouteOption, RouteSegment } from "../types";
import { InfoTip } from "./InfoTip";

interface LungCardProps {
  fastest: RouteOption;
  cleanest: RouteOption;
  activeSegment: RouteSegment | null;
  isPlaying: boolean;
}

const RIGHT_LUNG_PATH =
  "M 84 40 C 95 40, 102 52, 103 72 C 104 86, 107 98, 106 118 C 105 138, 102 156, 97 167 C 83 159, 64 156, 46 162 C 33 166, 23 172, 19 169 C 14 152, 14 128, 20 104 C 26 78, 42 54, 62 43 C 70 39, 77 40, 84 40 Z";

const LEFT_LUNG_PATH =
  "M 155 39 C 145 39, 138 51, 137 72 C 136 86, 135 96, 137 107 C 144 114, 158 122, 160 138 C 162 149, 155 157, 146 164 C 142 167, 146 173, 152 172 C 168 164, 186 163, 204 170 C 214 174, 221 177, 223 173 C 226 154, 225 128, 219 102 C 212 76, 196 52, 177 42 C 169 38, 162 39, 155 39 Z";

const TRACHEA_PATH =
  "M 111 7 C 111 10, 112 13, 112 17 L 112.5 64 C 112.5 69, 106 74, 94 82 L 96 90 C 108 83, 115 79, 120 77 C 125 79, 133 84, 147 92 L 150 84 C 135 75, 127.5 69, 127.5 64 L 128 17 C 128 13, 129 10, 129 7 Z";

const TRACHEA_RINGS = [15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65];

const BRONCHI_RIGHT_MAIN = [
  "M 118 71 C 108 77, 98 83, 89 91",
  "M 89 91 C 82 81, 77 69, 71 57",
  "M 89 91 C 74 96, 60 101, 46 105",
  "M 89 91 C 83 108, 78 124, 71 140",
];

const BRONCHI_RIGHT_FINE = [
  "M 71 57 C 64 51, 58 50, 52 54",
  "M 71 57 C 75 49, 80 46, 85 48",
  "M 77 72 C 66 71, 56 74, 46 80",
  "M 62 99 C 52 93, 42 91, 32 95",
  "M 56 103 C 46 112, 37 119, 28 124",
  "M 78 117 C 66 122, 54 128, 43 136",
  "M 76 127 C 84 134, 90 142, 92 151",
  "M 71 140 C 60 146, 48 150, 36 155",
  "M 71 140 C 72 148, 70 155, 65 159",
  "M 43 136 C 35 144, 29 152, 26 161",
];

const BRONCHI_LEFT_MAIN = [
  "M 122 71 C 133 78, 144 84, 155 92",
  "M 155 92 C 162 81, 168 68, 174 56",
  "M 155 92 C 170 96, 183 102, 196 108",
  "M 155 92 C 166 109, 177 125, 186 142",
];

const BRONCHI_LEFT_FINE = [
  "M 174 56 C 167 49, 161 46, 155 48",
  "M 174 56 C 181 52, 188 53, 194 59",
  "M 166 72 C 178 72, 189 76, 199 84",
  "M 180 100 C 191 96, 202 96, 211 101",
  "M 176 107 C 182 117, 184 127, 180 139",
  "M 180 120 C 192 124, 204 130, 214 138",
  "M 186 142 C 197 148, 207 153, 215 161",
  "M 186 142 C 177 149, 169 156, 162 162",
  "M 180 139 C 173 145, 168 152, 165 159",
  "M 214 138 C 216 147, 216 155, 213 163",
];

const ALVEOLI_RIGHT: [number, number, number][] = [
  [52, 54, 4.2], [85, 48, 3.6], [46, 80, 4.0], [32, 95, 4.3],
  [28, 124, 4.6], [43, 136, 4.8], [92, 151, 4.2], [36, 155, 4.9],
  [65, 159, 4.3], [26, 161, 4.2], [58, 146, 5.2], [80, 146, 4.4],
  [44, 114, 3.8], [62, 124, 3.7], [38, 142, 4.4], [52, 66, 3.2],
];

const ALVEOLI_LEFT: [number, number, number][] = [
  [155, 48, 3.6], [194, 59, 4.2], [199, 84, 4.0], [211, 101, 4.3],
  [214, 138, 4.7], [215, 161, 4.5], [162, 162, 4.3], [165, 159, 3.8],
  [213, 163, 4.0], [193, 151, 5.0], [176, 145, 4.6], [202, 126, 4.2],
  [190, 113, 3.9], [206, 148, 4.6], [184, 78, 3.4], [192, 136, 4.0],
];

const PARTICLE_PATHS = [
  "M 120 8 L 120 71 C 108 77, 98 83, 89 91 C 83 108, 78 124, 71 140 C 60 146, 48 150, 36 155",
  "M 120 8 L 120 71 C 133 78, 144 84, 155 92 C 166 109, 177 125, 186 142 C 197 148, 207 153, 215 161",
  "M 120 8 L 120 71 C 108 77, 98 83, 89 91 C 74 96, 60 101, 46 105 C 36 112, 31 119, 28 124",
  "M 120 8 L 120 71 C 133 78, 144 84, 155 92 C 170 96, 183 102, 196 108 C 204 118, 210 128, 214 138",
  "M 120 8 L 120 71 C 108 77, 98 83, 89 91 C 83 108, 78 124, 71 140 C 72 148, 70 155, 65 159",
];

function lerpHex(a: string, b: string, t: number): string {
  const c = Math.max(0, Math.min(1, t));
  const pa = parseInt(a.slice(1), 16);
  const pb = parseInt(b.slice(1), 16);
  const r = Math.round(((pa >> 16) & 255) + (((pb >> 16) & 255) - ((pa >> 16) & 255)) * c);
  const g = Math.round(((pa >> 8) & 255) + (((pb >> 8) & 255) - ((pa >> 8) & 255)) * c);
  const bl = Math.round((pa & 255) + ((pb & 255) - (pa & 255)) * c);
  return `#${((1 << 24) | (r << 16) | (g << 8) | bl).toString(16).slice(1)}`;
}

function LungGraphic({
  label,
  accent,
  doseUg,
  upperUg,
  bronchUg,
  deepUg,
  veLMin,
  maxDep,
  severity,
}: {
  label: string;
  accent: string;
  doseUg: number;
  upperUg: number;
  bronchUg: number;
  deepUg: number;
  veLMin: number;
  maxDep: number;
  severity: number;
}) {
  const uid = useId().replace(/:/g, "");
  const pulseSec = Math.max(1.25, Math.min(3.5, 76 / Math.max(veLMin, 10)));
  const upperRatio = Math.min(1, upperUg / Math.max(maxDep, 1));
  const bronchRatio = Math.min(1, bronchUg / Math.max(maxDep, 1));
  const deepRatio = Math.min(1, deepUg / Math.max(maxDep, 1));

  // Anatomically grounded tissue gradient: healthy oxygenated rose -> dusky smoky rose-amber
  const lobeHi = lerpHex("#d08489", "#b87a58", severity);
  const lobeMid = lerpHex("#9d5159", "#744439", severity);
  const lobeDeep = lerpHex("#572a33", "#362120", severity);
  const pleuraRim = lerpHex("#f3ced0", "#e6c38f", severity);
  const hazeColor = lerpHex("#d8b694", "#c97b3e", severity);
  const particleColor = lerpHex("#88c09b", "#f0be59", severity);
  const particleCount = severity > 0.58 ? 5 : severity > 0.34 ? 4 : 2;
  const flowDur = Math.max(2.1, pulseSec * 1.45);

  return (
    <div className="lung-box">
      <div className="lung-box-head">
        <span className="route-dot" style={{ backgroundColor: accent }} />
        <span className="lung-label">{label}</span>
      </div>
      <div className="lung-dose" style={{ color: accent }}>
        {doseUg.toFixed(1)} <span className="unit">µg PM₂.₅</span>
      </div>
      <div className="lung-ve">~{Math.round(veLMin)} L/min breathing</div>

      <svg
        viewBox="0 0 240 206"
        className="lung-svg"
        style={{ ["--pulse-sec" as string]: `${pulseSec.toFixed(2)}s` }}
        aria-label={`${label} anatomical lung exposure model`}
      >
        <defs>
          <linearGradient id={`trach-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#6c5d5c" />
            <stop offset="35%" stopColor="#c7aba8" />
            <stop offset="65%" stopColor="#dfc7c2" />
            <stop offset="100%" stopColor="#5b4c4c" />
          </linearGradient>

          <radialGradient id={`rLobe-${uid}`} cx="36%" cy="34%" r="72%">
            <stop offset="0%" stopColor={lobeHi} />
            <stop offset="52%" stopColor={lobeMid} />
            <stop offset="100%" stopColor={lobeDeep} />
          </radialGradient>

          <radialGradient id={`lLobe-${uid}`} cx="62%" cy="34%" r="72%">
            <stop offset="0%" stopColor={lobeHi} />
            <stop offset="52%" stopColor={lobeMid} />
            <stop offset="100%" stopColor={lobeDeep} />
          </radialGradient>

          <radialGradient id={`hazeR-${uid}`} cx="44%" cy="80%" r="54%">
            <stop offset="0%" stopColor={hazeColor} stopOpacity={0.14 + deepRatio * 0.42} />
            <stop offset="62%" stopColor={hazeColor} stopOpacity={0.05 + deepRatio * 0.16} />
            <stop offset="100%" stopColor={lobeDeep} stopOpacity="0" />
          </radialGradient>

          <radialGradient id={`hazeL-${uid}`} cx="60%" cy="80%" r="54%">
            <stop offset="0%" stopColor={hazeColor} stopOpacity={0.14 + deepRatio * 0.42} />
            <stop offset="62%" stopColor={hazeColor} stopOpacity={0.05 + deepRatio * 0.16} />
            <stop offset="100%" stopColor={lobeDeep} stopOpacity="0" />
          </radialGradient>

          <linearGradient id={`diaph-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#855158" stopOpacity="0.62" />
            <stop offset="100%" stopColor="#16161a" stopOpacity="0" />
          </linearGradient>

          <filter id={`softGlow-${uid}`} x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="2.1" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>

          <clipPath id={`clipR-${uid}`}>
            <path d={RIGHT_LUNG_PATH} />
          </clipPath>
          <clipPath id={`clipL-${uid}`}>
            <path d={LEFT_LUNG_PATH} />
          </clipPath>
        </defs>

        {/* Subtle diaphragm dome */}
        <g className="lung-diaphragm">
          <path
            d="M 16 196 Q 60 162, 120 176 Q 180 166, 224 196 L 224 205 L 16 205 Z"
            fill={`url(#diaph-${uid})`}
          />
          <path
            d="M 18 194 Q 60 162, 120 176 Q 180 166, 222 194"
            fill="none"
            stroke="#c58f93"
            strokeOpacity="0.35"
            strokeWidth="1.6"
          />
        </g>

        {/* Main lung expansion group */}
        <g className="lung-lobes">
          {/* Trachea & primary bronchi */}
          <path d={TRACHEA_PATH} fill={`url(#trach-${uid})`} stroke="#45373a" strokeWidth="1" />
          <path
            d="M 120 14 L 120 71"
            stroke="#2a1d22"
            strokeOpacity={0.35 + upperRatio * 0.25}
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="M 120 14 L 120 70"
            stroke="#dfb858"
            strokeOpacity={0.08 + upperRatio * 0.34}
            strokeWidth="3.2"
            strokeLinecap="round"
          />
          {TRACHEA_RINGS.map((y) => (
            <path
              key={y}
              d={`M 113 ${y} Q 120 ${y + 2.4} 127 ${y}`}
              fill="none"
              stroke="#f5efe6"
              strokeOpacity="0.52"
              strokeWidth="1.65"
              strokeLinecap="round"
            />
          ))}

          {/* Right Lung (viewer's left: 3 lobes) */}
          <g>
            <path d={RIGHT_LUNG_PATH} fill={`url(#rLobe-${uid})`} stroke={pleuraRim} strokeOpacity="0.36" strokeWidth="1.4" />
            <g clipPath={`url(#clipR-${uid})`}>
              {/* Subtle anterior surface lobule glow */}
              <ellipse cx="48" cy="78" rx="22" ry="30" fill="#f7dde0" fillOpacity="0.11" transform="rotate(-18 48 78)" />
              {/* Lower lobe particulate deposition haze */}
              <rect x="10" y="34" width="102" height="145" fill={`url(#hazeR-${uid})`} />

              {/* Alveolar clusters */}
              {ALVEOLI_RIGHT.map(([cx, cy, r], idx) => (
                <circle
                  key={`ra-${idx}`}
                  cx={cx}
                  cy={cy}
                  r={r * (0.85 + severity * 0.28)}
                  fill={severity > 0.45 ? "#e0a552" : "#e8d2d2"}
                  fillOpacity={0.08 + deepRatio * 0.26}
                  filter={idx % 3 === 0 ? `url(#softGlow-${uid})` : undefined}
                />
              ))}

              {/* Right bronchial tree */}
              {BRONCHI_RIGHT_MAIN.map((d, i) => (
                <g key={`rbm-${i}`}>
                  <path d={d} fill="none" stroke="#e9d2d0" strokeOpacity="0.48" strokeWidth={4.8 - i * 0.55} strokeLinecap="round" />
                  <path d={d} fill="none" stroke="#3c2229" strokeOpacity="0.72" strokeWidth={2.3 - i * 0.2} strokeLinecap="round" />
                  <path d={d} fill="none" stroke={severity > 0.45 ? "#dfb858" : "#9a86ad"} strokeOpacity={0.18 + bronchRatio * 0.42} strokeWidth={1.6} strokeLinecap="round" />
                </g>
              ))}
              {BRONCHI_RIGHT_FINE.map((d, i) => (
                <path
                  key={`rbf-${i}`}
                  d={d}
                  fill="none"
                  stroke="#f0d9d5"
                  strokeOpacity={0.34 + bronchRatio * 0.16}
                  strokeWidth="1.25"
                  strokeLinecap="round"
                />
              ))}

              {/* Right horizontal & oblique fissures */}
              <path d="M 107 97 Q 64 93 19 101" fill="none" stroke="#2c161d" strokeOpacity="0.6" strokeWidth="2.4" strokeLinecap="round" />
              <path d="M 107 98.5 Q 64 94.5 19 102.5" fill="none" stroke="#f2cfd1" strokeOpacity="0.16" strokeWidth="1" />
              <path d="M 19 101 Q 50 128 84 164" fill="none" stroke="#2c161d" strokeOpacity="0.65" strokeWidth="2.5" strokeLinecap="round" />
              <path d="M 20 102.5 Q 51 129.5 85 165.5" fill="none" stroke="#f2cfd1" strokeOpacity="0.14" strokeWidth="1" />

              {/* Specular pleural inner highlight */}
              <path d={RIGHT_LUNG_PATH} fill="none" stroke="#f5efe6" strokeOpacity="0.18" strokeWidth="4.5" />
            </g>
            <path d={RIGHT_LUNG_PATH} fill="none" stroke={accent} strokeOpacity={0.55} strokeWidth="1.15" />
          </g>

          {/* Left Lung (viewer's right: 2 lobes + cardiac notch & lingula) */}
          <g>
            <path d={LEFT_LUNG_PATH} fill={`url(#lLobe-${uid})`} stroke={pleuraRim} strokeOpacity="0.36" strokeWidth="1.4" />
            <g clipPath={`url(#clipL-${uid})`}>
              <ellipse cx="192" cy="78" rx="21" ry="29" fill="#f7dde0" fillOpacity="0.11" transform="rotate(18 192 78)" />
              <rect x="132" y="34" width="98" height="148" fill={`url(#hazeL-${uid})`} />

              {ALVEOLI_LEFT.map(([cx, cy, r], idx) => (
                <circle
                  key={`la-${idx}`}
                  cx={cx}
                  cy={cy}
                  r={r * (0.85 + severity * 0.28)}
                  fill={severity > 0.45 ? "#e0a552" : "#e8d2d2"}
                  fillOpacity={0.08 + deepRatio * 0.26}
                  filter={idx % 3 === 0 ? `url(#softGlow-${uid})` : undefined}
                />
              ))}

              {BRONCHI_LEFT_MAIN.map((d, i) => (
                <g key={`lbm-${i}`}>
                  <path d={d} fill="none" stroke="#e9d2d0" strokeOpacity="0.48" strokeWidth={4.6 - i * 0.5} strokeLinecap="round" />
                  <path d={d} fill="none" stroke="#3c2229" strokeOpacity="0.72" strokeWidth={2.2 - i * 0.2} strokeLinecap="round" />
                  <path d={d} fill="none" stroke={severity > 0.45 ? "#dfb858" : "#9a86ad"} strokeOpacity={0.18 + bronchRatio * 0.42} strokeWidth={1.6} strokeLinecap="round" />
                </g>
              ))}
              {BRONCHI_LEFT_FINE.map((d, i) => (
                <path
                  key={`lbf-${i}`}
                  d={d}
                  fill="none"
                  stroke="#f0d9d5"
                  strokeOpacity={0.34 + bronchRatio * 0.16}
                  strokeWidth="1.25"
                  strokeLinecap="round"
                />
              ))}

              {/* Left oblique fissure */}
              <path d="M 220 98 Q 186 123 155 169" fill="none" stroke="#2c161d" strokeOpacity="0.65" strokeWidth="2.5" strokeLinecap="round" />
              <path d="M 221 99.5 Q 187 124.5 156 170.5" fill="none" stroke="#f2cfd1" strokeOpacity="0.14" strokeWidth="1" />

              {/* Specular pleural inner highlight */}
              <path d={LEFT_LUNG_PATH} fill="none" stroke="#f5efe6" strokeOpacity="0.18" strokeWidth="4.5" />
            </g>
            <path d={LEFT_LUNG_PATH} fill="none" stroke={accent} strokeOpacity={0.55} strokeWidth="1.15" />
          </g>

          {/* Animated inhaled PM2.5 particles */}
          {PARTICLE_PATHS.slice(0, particleCount).map((p, idx) => (
            <circle key={`pt-${idx}`} r={severity > 0.48 ? 2.1 : 1.65} fill={particleColor} fillOpacity="0.88">
              <animateMotion
                dur={`${(flowDur + idx * 0.22).toFixed(2)}s`}
                begin={`${(-idx * 0.72).toFixed(2)}s`}
                repeatCount="indefinite"
                path={p}
              />
            </circle>
          ))}
        </g>
      </svg>

      <div className="dep-bars">
        <div className="dep-row">
          <span>Upper</span>
          <div className="dep-track">
            <div
              className="dep-fill"
              style={{ width: `${Math.min(100, upperRatio * 100)}%`, backgroundColor: "#DFB858" }}
            />
          </div>
          <span>{upperUg.toFixed(1)}</span>
        </div>
        <div className="dep-row">
          <span>Bronchial</span>
          <div className="dep-track">
            <div
              className="dep-fill"
              style={{ width: `${Math.min(100, bronchRatio * 100)}%`, backgroundColor: "#9A86AD" }}
            />
          </div>
          <span>{bronchUg.toFixed(1)}</span>
        </div>
        <div className="dep-row">
          <span>Alveolar</span>
          <div className="dep-track">
            <div
              className="dep-fill"
              style={{ width: `${Math.min(100, deepRatio * 100)}%`, backgroundColor: accent }}
            />
          </div>
          <span>{deepUg.toFixed(1)}</span>
        </div>
      </div>
    </div>
  );
}

export function LungCard({ fastest, cleanest, activeSegment, isPlaying }: LungCardProps) {
  const fDep = fastest.summary.deposition_ug;
  const cDep = cleanest.summary.deposition_ug;
  const maxDep = Math.max(
    fDep.upper_airway,
    fDep.tracheobronchial,
    fDep.deep_alveolar,
    cDep.upper_airway,
    cDep.tracheobronchial,
    cDep.deep_alveolar,
    1
  );

  const minDose = Math.min(fastest.summary.dose_ug, cleanest.summary.dose_ug);
  const maxDose = Math.max(fastest.summary.dose_ug, cleanest.summary.dose_ug, 1);
  const severityOf = (doseUg: number) =>
    Math.min(
      1,
      0.08 +
        0.48 * Math.min(1, doseUg / 52) +
        0.44 * Math.max(0, (doseUg - minDose) / Math.max(maxDose - minDose, 4))
    );

  const activeCleanVe = activeSegment ? activeSegment.ve_l_min : cleanest.summary.peak_ve_l_min * 0.72;
  const activeFastVe = activeSegment
    ? activeSegment.ve_l_min * (fastest.summary.peak_ve_l_min / Math.max(cleanest.summary.peak_ve_l_min, 1))
    : fastest.summary.peak_ve_l_min * 0.78;

  return (
    <section className="card">
      <div className="card-head">
        <h3>Inhaled Lung Dose Proxy {" "}<InfoTip align="center" text="Total µg of fine dust breathed in over the trip, adjusted for pace and uphill effort. Upper = nose & throat · Bronchial = main airways · Alveolar = deep air sacs." /></h3>
        <span className="pill-muted">{isPlaying ? "Live replay" : "Full trip"}</span>
      </div>
      <div className="lung-grid">
        <LungGraphic
          label="Fastest"
          accent="#DFB858"
          doseUg={fastest.summary.dose_ug}
          upperUg={fDep.upper_airway}
          bronchUg={fDep.tracheobronchial}
          deepUg={fDep.deep_alveolar}
          veLMin={activeFastVe}
          maxDep={maxDep}
          severity={severityOf(fastest.summary.dose_ug)}
        />
        <LungGraphic
          label="Cleanest"
          accent="#88C09B"
          doseUg={cleanest.summary.dose_ug}
          upperUg={cDep.upper_airway}
          bronchUg={cDep.tracheobronchial}
          deepUg={cDep.deep_alveolar}
          veLMin={activeCleanVe}
          maxDep={maxDep}
          severity={severityOf(cleanest.summary.dose_ug)}
        />
      </div>
      <p className="micro-note">
        Headline tracks <strong>PM₂.₅</strong> only; airway bars include combined{" "}
        <strong>PM₂.₅ + coarse PM₁₀</strong> deposition (µg, illustrative model).
      </p>
      {activeSegment && (
        <div className="segment-note">
          <strong>Now:</strong> {activeSegment.note}
        </div>
      )}
    </section>
  );
}