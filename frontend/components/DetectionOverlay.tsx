"use client";

import React, { useMemo, useState } from "react";
import { Eye, EyeOff, Crosshair } from "lucide-react";

/**
 * A detection box as returned by the backend in `bounding_boxes`.
 * `bbox` is normalized [x1, y1, x2, y2] in the 0..1 range of the original image.
 */
export interface DetectionBox {
  label: string;
  confidence?: number;
  bbox: number[];
  color?: string;
  department?: string;
  /** "zone" marks an area outline (e.g. a congestion zone) rather than a single object. */
  kind?: string;
  /** Optional exact outline (normalized [x, y] points), e.g. the water surface of a flood. */
  polygon?: number[][];
}

const DEFAULT_COLOR = "#ef4444";

function clamp01(v: number) {
  return Math.min(1, Math.max(0, v));
}

/** Keep only boxes with a usable, normalized bbox. */
export function normalizeBoxes(raw: unknown): DetectionBox[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(
      (b): b is DetectionBox =>
        !!b &&
        typeof b === "object" &&
        Array.isArray((b as DetectionBox).bbox) &&
        (b as DetectionBox).bbox.length === 4 &&
        (b as DetectionBox).bbox.every((v) => typeof v === "number" && Number.isFinite(v))
    )
    .map((b) => {
      const [x1, y1, x2, y2] = b.bbox.map(clamp01);
      const polygon =
        Array.isArray(b.polygon) && b.polygon.length >= 3
          ? b.polygon
              .filter((pt) => Array.isArray(pt) && pt.length >= 2 && pt.every((v) => typeof v === "number" && Number.isFinite(v)))
              .map((pt) => [clamp01(pt[0]), clamp01(pt[1])])
          : undefined;
      return {
        ...b,
        bbox: [Math.min(x1, x2), Math.min(y1, y2), Math.max(x1, x2), Math.max(y1, y2)],
        polygon: polygon && polygon.length >= 3 ? polygon : undefined,
      };
    })
    .filter((b) => b.bbox[2] - b.bbox[0] > 0.002 && b.bbox[3] - b.bbox[1] > 0.002);
}

/** Group label for the legend: "Vehicle (car)" and "Vehicle (bus)" both count as "Vehicle". */
function legendKey(label: string) {
  return label.replace(/\s*\(.*\)\s*$/, "").trim() || label;
}

interface DetectionOverlayProps {
  src: string;
  alt: string;
  boxes: DetectionBox[];
  /** Compact mode: no labels, legend or toggle (for small thumbnails). */
  compact?: boolean;
  /** Tailwind classes limiting the image height, e.g. "max-h-72". */
  maxHeightClass?: string;
  /** Extra content rendered on top of the image (e.g. a filename pill). */
  children?: React.ReactNode;
}

export default function DetectionOverlay({
  src,
  alt,
  boxes,
  compact = false,
  maxHeightClass = "max-h-72",
  children,
}: DetectionOverlayProps) {
  const [visible, setVisible] = useState(true);
  const [hovered, setHovered] = useState<number | null>(null);

  // Zones are drawn first so object boxes sit on top of them.
  const ordered = useMemo(() => {
    const zones = boxes.filter((b) => b.kind === "zone");
    const objects = boxes.filter((b) => b.kind !== "zone");
    return [...zones, ...objects];
  }, [boxes]);

  const legend = useMemo(() => {
    const map = new Map<string, { color: string; count: number; zone: boolean }>();
    for (const b of ordered) {
      const key = legendKey(b.label);
      const entry = map.get(key);
      if (entry) entry.count += 1;
      else map.set(key, { color: b.color || DEFAULT_COLOR, count: 1, zone: b.kind === "zone" });
    }
    return Array.from(map.entries());
  }, [ordered]);

  // With many boxes, per-box labels overlap; show them only for zones and on hover.
  const objectCount = ordered.filter((b) => b.kind !== "zone").length;
  const labelAll = !compact && objectCount <= 6;

  return (
    <div className="w-full">
      <div className="relative w-full flex items-center justify-center bg-slate-900 rounded-lg overflow-hidden">
        {/* The wrapper shrinks to the rendered image so percentage positions match the photo exactly. */}
        <div className="relative inline-block max-w-full">
          <img src={src} alt={alt} className={`block max-w-full w-auto h-auto ${maxHeightClass}`} />

          {/* Exact outlines (e.g. flood water) under the boxes */}
          {visible && ordered.some((b) => b.polygon) && (
            <svg
              className="absolute inset-0 w-full h-full pointer-events-none"
              viewBox="0 0 1 1"
              preserveAspectRatio="none"
              style={{ zIndex: 4 }}
            >
              {ordered.map((b, i) =>
                b.polygon ? (
                  <polygon
                    key={i}
                    points={b.polygon.map(([x, y]) => `${x},${y}`).join(" ")}
                    fill={`${b.color || DEFAULT_COLOR}40`}
                    stroke={b.color || DEFAULT_COLOR}
                    strokeWidth={compact ? 1.5 : 2}
                    vectorEffect="non-scaling-stroke"
                    opacity={hovered !== null && hovered !== i ? 0.35 : 1}
                  />
                ) : null
              )}
            </svg>
          )}

          {visible &&
            ordered.map((b, i) => {
              const [x1, y1, x2, y2] = b.bbox;
              const color = b.color || DEFAULT_COLOR;
              const isZone = b.kind === "zone";
              const isHovered = hovered === i;
              const dimmed = hovered !== null && !isHovered;
              const showLabel = !compact && (isZone || labelAll || isHovered);
              const conf =
                typeof b.confidence === "number" && b.confidence > 0
                  ? ` ${Math.round(b.confidence * 100)}%`
                  : "";
              // Put the label inside the box when the box touches the top edge.
              const labelInside = y1 < 0.06;

              return (
                <div
                  key={i}
                  onMouseEnter={() => !compact && setHovered(i)}
                  onMouseLeave={() => !compact && setHovered(null)}
                  className="absolute transition-opacity duration-150"
                  style={{
                    left: `${x1 * 100}%`,
                    top: `${y1 * 100}%`,
                    width: `${(x2 - x1) * 100}%`,
                    height: `${(y2 - y1) * 100}%`,
                    border: b.polygon
                      ? `1px dashed ${color}99`
                      : `${compact ? 1.5 : isZone ? 2.5 : 2}px ${isZone ? "dashed" : "solid"} ${color}`,
                    backgroundColor: b.polygon ? "transparent" : isZone ? `${color}14` : isHovered ? `${color}33` : `${color}1a`,
                    boxShadow: isHovered ? `0 0 0 1px ${color}, 0 0 12px ${color}99` : undefined,
                    opacity: dimmed ? 0.35 : 1,
                    zIndex: isHovered ? 30 : isZone ? 5 : 10,
                    pointerEvents: compact ? "none" : "auto",
                  }}
                  title={compact ? undefined : `${b.label}${conf}`}
                >
                  {showLabel && (
                    <span
                      className="absolute left-0 whitespace-nowrap px-1.5 py-0.5 text-[10px] font-bold leading-none text-white rounded-sm shadow"
                      style={{
                        backgroundColor: color,
                        top: labelInside ? 0 : undefined,
                        bottom: labelInside ? undefined : "100%",
                        marginBottom: labelInside ? undefined : 2,
                      }}
                    >
                      {b.label}
                      {conf}
                    </span>
                  )}
                </div>
              );
            })}
        </div>

        {children}
      </div>

      {!compact && ordered.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[11px] text-slate-600">
          <span className="flex items-center gap-1 font-semibold text-slate-800">
            <Crosshair className="w-3.5 h-3.5 text-blue-600" />
            AI located {objectCount > 0 ? `${objectCount} object${objectCount === 1 ? "" : "s"}` : "the hazard area"}:
          </span>
          {legend.map(([label, { color, count, zone }]) => (
            <span key={label} className="flex items-center gap-1">
              <span
                className="inline-block w-3 h-3 rounded-sm"
                style={{ border: `2px ${zone ? "dashed" : "solid"} ${color}`, backgroundColor: `${color}26` }}
              />
              {label}
              {!zone && count > 1 ? ` ×${count}` : ""}
            </span>
          ))}
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            className="ml-auto flex items-center gap-1 text-blue-600 hover:text-blue-800 font-semibold"
          >
            {visible ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            {visible ? "Hide boxes" : "Show boxes"}
          </button>
        </div>
      )}
    </div>
  );
}
