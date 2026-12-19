import { useEffect, useRef, useState } from "react";
import { Crosshair, MapPin, Search, X } from "lucide-react";
import { searchPlaces } from "../api";
import type { EndpointRef, Landmark, SearchResult } from "../types";

interface PlaceSearchInputProps {
  id: string;
  displayValue: string;
  landmarks: Landmark[];
  pickActive: boolean;
  pickTitle: string;
  onTogglePick: () => void;
  onSelect: (ref: EndpointRef, label: string) => void;
}

const BADGE_LABEL: Record<SearchResult["kind"], string> = {
  landmark: "Landmark",
  street: "Street",
  osm: "OSM",
};

export function PlaceSearchInput({
  id,
  displayValue,
  landmarks,
  pickActive,
  pickTitle,
  onTogglePick,
  onSelect,
}: PlaceSearchInputProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [open, setOpen] = useState(false);
  const [openUp, setOpenUp] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [osmLoading, setOsmLoading] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);
  const [note, setNote] = useState("");

  const updateMenuDirection = () => {
    const rect = inputRef.current?.getBoundingClientRect();
    if (!rect) return;
    const spaceBelow = window.innerHeight - rect.bottom;
    const spaceAbove = rect.top;
    setOpenUp(spaceBelow < 240 && spaceAbove > spaceBelow);
  };

  useEffect(() => {
    const onDocClick = (evt: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(evt.target as Node)) {
        setOpen(false);
        setQuery("");
        setActiveIdx(-1);
        setNote("");
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  useEffect(() => {
    if (!open) return;
    updateMenuDirection();
    window.addEventListener("resize", updateMenuDirection);
    return () => window.removeEventListener("resize", updateMenuDirection);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setResults(
        landmarks.map((lm) => ({
          label: lm.label,
          kind: "landmark" as const,
          landmark_id: lm.id,
          lat: lm.lat,
          lon: lm.lon,
          subtitle: "Corridor landmark",
        }))
      );
      setActiveIdx(-1);
      setLoading(false);
      setNote("");
      return;
    }

    let alive = true;
    setLoading(true);
    setNote("");
    const timer = window.setTimeout(() => {
      searchPlaces(trimmed, false, 8)
        .then((res) => {
          if (!alive) return;
          setResults(res.results);
          setActiveIdx(res.results.length ? 0 : -1);
          if (res.note) setNote(res.note);
        })
        .catch(() => {
          if (!alive) return;
          setResults([]);
          setNote("Restart local_server.py to enable /search.");
        })
        .finally(() => {
          if (alive) setLoading(false);
        });
    }, 120);

    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [open, query, landmarks]);

  const choose = (item: SearchResult) => {
    if (item.kind === "landmark" && item.landmark_id) {
      onSelect(item.landmark_id, item.label);
    } else {
      onSelect({ lat: item.lat, lon: item.lon }, item.label);
    }
    setOpen(false);
    setQuery("");
    setActiveIdx(-1);
    setNote("");
    inputRef.current?.blur();
  };

  const runOsmLookup = () => {
    const trimmed = query.trim();
    if (trimmed.length < 2 || osmLoading) return;
    setOsmLoading(true);
    setNote("");
    searchPlaces(trimmed, true, 8)
      .then((res) => {
        setResults(res.results);
        setActiveIdx(res.results.length ? 0 : -1);
        if (res.note) {
          setNote(res.note);
        } else if (!res.results.length) {
          setNote("No places found inside the central Bengaluru corridor.");
        }
      })
      .catch(() => {
        setNote("OSM search failed — check internet or server.");
      })
      .finally(() => setOsmLoading(false));
  };

  const onKeyDown = (evt: React.KeyboardEvent<HTMLInputElement>) => {
    if (evt.key === "ArrowDown") {
      evt.preventDefault();
      if (!results.length) return;
      setActiveIdx((prev) => (prev + 1) % results.length);
    } else if (evt.key === "ArrowUp") {
      evt.preventDefault();
      if (!results.length) return;
      setActiveIdx((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
    } else if (evt.key === "Enter") {
      evt.preventDefault();
      if (activeIdx >= 0 && activeIdx < results.length) {
        choose(results[activeIdx]);
      } else if (query.trim().length >= 2) {
        runOsmLookup();
      }
    } else if (evt.key === "Escape") {
      setOpen(false);
      setQuery("");
      setActiveIdx(-1);
      inputRef.current?.blur();
    }
  };

  return (
    <div className={`combo-row ${open ? "is-open" : ""}`} ref={wrapRef}>
      <div className="combo-input-wrap">
        <Search size={13} className="combo-icon" />
        <input
          ref={inputRef}
          id={id}
          type="text"
          className="combo-input"
          value={open ? query : displayValue}
          placeholder={open ? `Search streets or places (was: ${displayValue})` : "Search corridor..."}
          autoComplete="off"
          onFocus={() => {
            updateMenuDirection();
            setOpen(true);
            setQuery("");
          }}
          onChange={(e) => {
            updateMenuDirection();
            setOpen(true);
            setQuery(e.target.value);
          }}
          onKeyDown={onKeyDown}
        />
        {open && query && (
          <button
            type="button"
            className="combo-clear"
            aria-label="Clear search"
            onClick={() => {
              setQuery("");
              inputRef.current?.focus();
            }}
          >
            <X size={13} />
          </button>
        )}
        {open && (
          <div className={`combo-menu ${openUp ? "open-up" : ""}`} role="listbox">
            {loading && <div className="combo-status">Searching streets…</div>}
            {!loading &&
              results.map((item, idx) => (
                <button
                  key={`${item.kind}-${item.label}-${item.lat}-${item.lon}`}
                  type="button"
                  role="option"
                  aria-selected={idx === activeIdx}
                  className={`combo-option ${idx === activeIdx ? "active" : ""}`}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onClick={() => choose(item)}
                >
                  <MapPin size={13} className={`pin-${item.kind}`} />
                  <span className="combo-opt-text">
                    <strong>{item.label}</strong>
                    <small>{item.subtitle}</small>
                  </span>
                  <span className={`kind-badge kind-${item.kind}`}>
                    {BADGE_LABEL[item.kind]}
                  </span>
                </button>
              ))}
            {!loading && !results.length && query.trim() && (
              <div className="combo-status">No local street match for “{query.trim()}”.</div>
            )}
            {note && <div className="combo-note">{note}</div>}
            {query.trim().length >= 2 && (
              <button
                type="button"
                className="combo-osm-btn"
                disabled={osmLoading}
                onClick={runOsmLookup}
              >
                <Search size={12} />
                {osmLoading
                  ? "Searching OpenStreetMap…"
                  : `Search “${query.trim()}” on OSM (corridor)`}
              </button>
            )}
          </div>
        )}
      </div>
      <button
        type="button"
        className={`icon-btn ${pickActive ? "active" : ""}`}
        title={pickTitle}
        onClick={onTogglePick}
      >
        <Crosshair size={15} />
      </button>
    </div>
  );
}