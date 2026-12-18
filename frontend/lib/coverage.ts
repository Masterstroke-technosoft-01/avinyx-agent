import type { DetectionBox } from "../components/DetectionOverlay";

/** Grid used to measure the photo. Counting cells means overlapping boxes are not counted twice. */
const GRID = 200;

/** Not a hazard itself: the congestion zone around the vehicles is what gets measured */
const isVehicle = (b: DetectionBox) => /^vehicle\b/i.test(b.label);
/** Without an outline this box is only the part of the photo where the burst was recognised, not its size */
const isSearchArea = (b: DetectionBox) => b.label === "Burst Pipe / Water" && !b.polygon;
const isMeasurable = (b: DetectionBox) => !isVehicle(b) && !isSearchArea(b);

function insidePolygon(x: number, y: number, points: number[][]) {
  let inside = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const [xi, yi] = points[i];
    const [xj, yj] = points[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

const covers = (b: DetectionBox, x: number, y: number) =>
  x >= b.bbox[0] && x <= b.bbox[2] && y >= b.bbox[1] && y <= b.bbox[3] && (!b.polygon || insidePolygon(x, y, b.polygon));

/** Share of the photo (0..1) covered by these boxes together */
function share(boxes: DetectionBox[]) {
  let cells = 0;
  for (let row = 0; row < GRID; row++) {
    for (let col = 0; col < GRID; col++) {
      if (boxes.some((b) => covers(b, (col + 0.5) / GRID, (row + 0.5) / GRID))) cells++;
    }
  }
  return cells / (GRID * GRID);
}

/** "32%" for an exact outline, "About 32%" for a rectangle, which is always a little larger than the hazard */
function format(boxes: DetectionBox[]) {
  const percent = Math.round(share(boxes) * 100);
  if (percent < 1) return "Less than 1%";
  return boxes.every((b) => b.polygon) ? `${percent}%` : `About ${percent}%`;
}

/** Share of the photo covered by one box, or null when its size means nothing */
export const boxCoverage = (b: DetectionBox): string | null => (isMeasurable(b) ? format([b]) : null);

/** Share of the photo covered by each hazard, e.g. "About 32%" or "Pothole: About 12%, Garbage / Waste: About 8%" */
export function coverageText(boxes: DetectionBox[]): string | null {
  const groups = new Map<string, DetectionBox[]>();
  for (const b of boxes.filter(isMeasurable)) groups.set(b.label, [...(groups.get(b.label) ?? []), b]);
  if (groups.size === 0) return null;
  if (groups.size === 1) return format([...groups.values()][0]);
  return [...groups].map(([label, group]) => `${label}: ${format(group)}`).join(", ");
}

/**
 * What to show for a hazard: the area it covers or, when that cannot be measured, how sure the AI is.
 * `confidence` (0..1) is the AI's overall value; without it the strongest box is used.
 */
export function areaOrConfidence(boxes: DetectionBox[], confidence?: number | null): { label: string; value: string } {
  const area = coverageText(boxes);
  if (area) return { label: "Area covered", value: area };
  const sure = confidence || Math.max(0, ...boxes.filter((b) => !isVehicle(b)).map((b) => b.confidence ?? 0));
  if (!sure) return { label: "Area covered", value: "Not available" };
  return { label: "AI confidence", value: sure >= 0.995 ? "Over 99%" : `${Math.round(sure * 100)}%` };
}
