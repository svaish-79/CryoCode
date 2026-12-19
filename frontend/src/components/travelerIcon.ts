import L from "leaflet";
import type { ActivityMode, RouteId } from "../types";

const ROUTE_COLORS: Record<RouteId, string> = {
  cleanest: "#4ADE80",
  balanced: "#529BFF",
  fastest: "#DFB858",
};

function renderWalkerSvg(accent: string): string {
  return `
    <svg viewBox="0 0 48 48" width="46" height="46" aria-hidden="true">
      <ellipse cx="24" cy="40.5" rx="9" ry="2.8" fill="rgba(0,0,0,0.48)" />
      <circle cx="24" cy="26" r="16" fill="${accent}" fill-opacity="0.18" stroke="${accent}" stroke-opacity="0.7" stroke-width="1.2" />
      <g class="bm-walk-leg bm-leg-b">
        <path d="M23.5 26.5 L24 33 L25 38.5" fill="none" stroke="#B0A99F" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round" />
      </g>
      <g class="bm-walk-arm bm-arm-b">
        <path d="M24 18.5 L25 23 L26.8 26" fill="none" stroke="#B0A99F" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
      </g>
      <g class="bm-walk-bob">
        <path d="M24 17.2 L23.5 26.5" fill="none" stroke="${accent}" stroke-width="3.6" stroke-linecap="round" />
        <path d="M24 17.2 L23.5 26.5" fill="none" stroke="#F5EFE6" stroke-width="1.6" stroke-linecap="round" stroke-opacity="0.5" />
        <circle cx="24.2" cy="11.8" r="3.9" fill="#F5EFE6" stroke="#16161A" stroke-width="1.1" />
      </g>
      <g class="bm-walk-leg bm-leg-a">
        <path d="M23.5 26.5 L24 33 L25.5 38.5" fill="none" stroke="#F5EFE6" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
      </g>
      <g class="bm-walk-arm bm-arm-a">
        <path d="M24 18.5 L25 23 L27.2 26" fill="none" stroke="#F5EFE6" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
      </g>
    </svg>
  `;
}

function renderRunnerSvg(accent: string): string {
  return `
    <svg viewBox="0 0 48 48" width="46" height="46" aria-hidden="true">
      <ellipse cx="24" cy="40.5" rx="10" ry="2.8" fill="rgba(0,0,0,0.5)" />
      <circle cx="24" cy="26" r="16.5" fill="${accent}" fill-opacity="0.18" stroke="${accent}" stroke-opacity="0.72" stroke-width="1.2" />
      <g class="bm-puffs">
        <line x1="6" y1="31" x2="12.5" y2="31" stroke="${accent}" stroke-width="1.8" stroke-linecap="round" />
        <line x1="4" y1="26.5" x2="10.5" y2="26.5" stroke="#F5EFE6" stroke-width="1.4" stroke-linecap="round" stroke-opacity="0.75" />
      </g>
      <g class="bm-jog-lean">
        <g class="bm-jog-leg bm-leg-b">
          <path d="M23.5 25.5 L26.5 32 L21.5 36.5" fill="none" stroke="#B0A99F" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
        </g>
        <g class="bm-jog-arm bm-arm-b">
          <path d="M24 18 L27.2 22 L30.5 19.5" fill="none" stroke="#B0A99F" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
        </g>
        <g class="bm-jog-bob">
          <path d="M24.2 16.8 L23.5 25.5" fill="none" stroke="${accent}" stroke-width="3.8" stroke-linecap="round" />
          <circle cx="25" cy="11.4" r="3.9" fill="#F5EFE6" stroke="#16161A" stroke-width="1.1" />
        </g>
        <g class="bm-jog-leg bm-leg-a">
          <path d="M23.5 25.5 L26.5 32 L21.5 36.5" fill="none" stroke="#F5EFE6" stroke-width="3.1" stroke-linecap="round" stroke-linejoin="round" />
        </g>
        <g class="bm-jog-arm bm-arm-a">
          <path d="M24 18 L27.2 22 L30.5 19.5" fill="none" stroke="#F5EFE6" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round" />
        </g>
      </g>
    </svg>
  `;
}

function renderCyclistSvg(accent: string): string {
  return `
    <svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true">
      <ellipse cx="24" cy="40.5" rx="14.5" ry="2.8" fill="rgba(0,0,0,0.52)" />
      <circle cx="24" cy="25" r="18" fill="${accent}" fill-opacity="0.16" stroke="${accent}" stroke-opacity="0.7" stroke-width="1.2" />
      <g class="bm-puffs">
        <line x1="2.5" y1="31.5" x2="7.5" y2="31.5" stroke="${accent}" stroke-width="1.6" stroke-linecap="round" />
        <line x1="4" y1="27.5" x2="8.5" y2="27.5" stroke="#F5EFE6" stroke-width="1.3" stroke-linecap="round" stroke-opacity="0.7" />
      </g>
      <g class="bm-wheel-rear">
        <circle cx="14" cy="31.5" r="6.8" fill="rgba(22,22,26,0.55)" stroke="#F5EFE6" stroke-width="2" />
        <line x1="14" y1="25" x2="14" y2="38" stroke="#B0A99F" stroke-width="1" />
        <line x1="7.5" y1="31.5" x2="20.5" y2="31.5" stroke="#B0A99F" stroke-width="1" />
        <circle cx="14" cy="31.5" r="1.4" fill="${accent}" />
      </g>
      <g class="bm-wheel-front">
        <circle cx="34" cy="31.5" r="6.8" fill="rgba(22,22,26,0.55)" stroke="#F5EFE6" stroke-width="2" />
        <line x1="34" y1="25" x2="34" y2="38" stroke="#B0A99F" stroke-width="1" />
        <line x1="27.5" y1="31.5" x2="40.5" y2="31.5" stroke="#B0A99F" stroke-width="1" />
        <circle cx="34" cy="31.5" r="1.4" fill="${accent}" />
      </g>
      <path d="M14 31.5 L23 31.5 L19.2 22.5 Z M23 31.5 L30.2 21.8 L19.2 22.5 M30.2 21.8 L34 31.5 M30.2 21.8 L31.2 19 L33.5 19 M17.5 22.3 L21.2 22.3"
        fill="none" stroke="${accent}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
      <g class="bm-cycle-crank">
        <circle cx="23" cy="31.5" r="1.6" fill="#F5EFE6" />
        <line x1="23" y1="31.5" x2="25.8" y2="34.5" stroke="#F5EFE6" stroke-width="1.8" stroke-linecap="round" />
      </g>
      <g class="bm-cycle-rider">
        <path d="M20 21 L25.8 15.2 L32 19" fill="none" stroke="#F5EFE6" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M20.2 21.5 L24.5 26.5 L23.8 32" fill="none" stroke="#B0A99F" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
        <circle cx="27.3" cy="11.2" r="3.4" fill="#F5EFE6" stroke="#16161A" stroke-width="1" />
        <path d="M24 10.6 Q27.5 6.8 30.8 10.4 Z" fill="${accent}" />
      </g>
    </svg>
  `;
}

export function createTravelerIcon(
  activity: ActivityMode,
  routeId: RouteId,
  facing: "left" | "right",
  isPlaying: boolean
): L.DivIcon {
  const accent = ROUTE_COLORS[routeId] || "#88C09B";
  const body =
    activity === "cycle"
      ? renderCyclistSvg(accent)
      : activity === "jog"
      ? renderRunnerSvg(accent)
      : renderWalkerSvg(accent);

  const flipClass = facing === "left" ? "face-left" : "face-right";
  const playClass = isPlaying ? "is-playing" : "is-paused";

  return L.divIcon({
    className: "bm-traveler-icon",
    html: `<div class="bm-traveler-wrap ${flipClass} ${playClass}">${body}</div>`,
    iconSize: [48, 48],
    iconAnchor: [24, 41],
  });
}
