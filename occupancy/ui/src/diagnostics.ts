/**
 * Matches a model's boxes to one image's labels. It measures agreement between
 * the two, not accuracy: `docs/UI.md` § `diagnostics.ts` matches the model's
 * boxes to the labels.
 */

import type { CarLabel, Point } from '@rails49/r49';
import type { Detection, Frame } from './detection.js';
import { boxCorners, carWidthPx, polygonIoU } from './detection.js';
import { carCorners } from './geometry.js';
import type { Rect } from './geometry.js';

/**
 * `pose-off` is a matched pair that overlaps too little. `duplicate` is a
 * second box on a car another box matched, and `phantom` a box that matches no label.
 */
export type FindingKind = 'agreed' | 'pose-off' | 'missed' | 'phantom' | 'duplicate';

export interface PoseDeviation {
  /** Angle between the two long axes, in degrees, undirected. */
  readonly angleDeg: number;
  /** Predicted length ÷ labelled length. */
  readonly lengthRatio: number;
  /** Centre-to-centre distance, in car widths. */
  readonly offsetWidths: number;
  /** Predicted width ÷ the DPT-derived width. Reported, never matched on. */
  readonly widthRatio: number;
}

export interface Finding {
  readonly kind: FindingKind;
  /**
   * The label, or `null` for a phantom. A duplicate carries the label it
   * duplicates, which a more confident box matched.
   */
  readonly label: CarLabel | null;
  /** The predicted box, or `null` for a miss. */
  readonly detection: Detection | null;
  /** Width-normalized IoU with `label`, or `null` when there is only one side. */
  readonly iou: number | null;
  /** How the pair disagrees. `null` unless the kind is `pose-off`. */
  readonly deviation: PoseDeviation | null;
}

export interface ImageDiagnostics {
  readonly filename: string;
  /**
   * Whether a person marked every car in the image labelled. Without it a
   * phantom may be a car nobody has labelled yet.
   */
  readonly labeledComplete: boolean;
  readonly labels: readonly CarLabel[];
  readonly detections: readonly Detection[];
  readonly findings: readonly Finding[];
  readonly counts: Readonly<Record<FindingKind, number>>;
  /** How many findings are not `agreed`. */
  readonly disagreements: number;
  /** Lowest confidence among this image's detections; `null` with none. */
  readonly worstConfidence: number | null;
}

/**
 * The least width-normalized IoU for a box and a label to be the same car.
 * Loose on purpose: a higher one turns a badly posed box into a miss and a
 * phantom.
 */
export const MATCH_IOU = 0.15;

/**
 * The least width-normalized IoU for a matched pair to be `agreed`. Not the
 * usual 0.5, which a box half the car's length reaches.
 */
export const AGREE_IOU = 0.7;

/**
 * The rectangle a detection is matched by: its own centre, angle and length, at
 * the DPT-derived width a label has.
 */
export function normalizedBoxCorners(detection: Detection, dpt: number): readonly Point[] {
  return boxCorners({ ...detection, width: carWidthPx(dpt) });
}

/** Smallest angle between two undirected axes, in degrees. A car has no front. */
function axisDeltaDeg(a: number, b: number): number {
  let delta = Math.abs(a - b) % Math.PI;
  if (delta > Math.PI / 2) delta = Math.PI - delta;
  return (delta * 180) / Math.PI;
}

function labelCentre(label: CarLabel): Point {
  return { x: (label.p0.x + label.p1.x) / 2, y: (label.p0.y + label.p1.y) / 2 };
}

function labelLength(label: CarLabel): number {
  return Math.hypot(label.p1.x - label.p0.x, label.p1.y - label.p0.y);
}

function labelAngle(label: CarLabel): number {
  return Math.atan2(label.p1.y - label.p0.y, label.p1.x - label.p0.x);
}

export interface DiagnoseInput {
  readonly filename: string;
  readonly labeledComplete: boolean;
  readonly labels: readonly CarLabel[];
  readonly detections: readonly Detection[];
  /**
   * The layout's DPT. With none there is no car width and nothing to compare;
   * the caller handles that.
   */
  readonly dpt: number;
}

/**
 * Matches one image's detections to its labels: the most confident box first,
 * each to the free label it overlaps most.
 */
export function diagnoseImage(input: DiagnoseInput): ImageDiagnostics {
  const { filename, labeledComplete, labels, detections, dpt } = input;

  const labelPolygons = labels.map(label => carCorners(label.p0, label.p1, dpt));
  const boxPolygons = detections.map(detection => normalizedBoxCorners(detection, dpt));
  const width = carWidthPx(dpt);

  const takenLabels = new Set<number>();
  const findings: Finding[] = [];

  const byConfidence = detections
    .map((detection, index) => ({ detection, index }))
    .sort((a, b) => b.detection.confidence - a.detection.confidence);

  for (const { detection, index } of byConfidence) {
    let best = -1;
    let bestIoU = MATCH_IOU;
    // The label another box took that this one overlaps most. With no free label
    // and one of these, this box is a duplicate and not a phantom.
    let takenBest = -1;
    let takenBestIoU = MATCH_IOU;

    for (let l = 0; l < labels.length; l++) {
      const iou = polygonIoU(boxPolygons[index], labelPolygons[l]);
      if (takenLabels.has(l)) {
        if (iou >= takenBestIoU) {
          takenBest = l;
          takenBestIoU = iou;
        }
        continue;
      }
      if (iou >= bestIoU) {
        best = l;
        bestIoU = iou;
      }
    }

    if (best < 0) {
      const duplicates = takenBest >= 0;
      findings.push({
        kind: duplicates ? 'duplicate' : 'phantom',
        label: duplicates ? labels[takenBest] : null,
        detection,
        iou: duplicates ? takenBestIoU : null,
        deviation: null,
      });
      continue;
    }

    takenLabels.add(best);
    const label = labels[best];
    const centre = labelCentre(label);
    const length = labelLength(label);
    const deviation: PoseDeviation = {
      angleDeg: axisDeltaDeg(detection.angle, labelAngle(label)),
      lengthRatio: length > 0 ? detection.length / length : 1,
      offsetWidths:
        Math.hypot(detection.centre.x - centre.x, detection.centre.y - centre.y) / width,
      widthRatio: detection.width / width,
    };

    const agreed = bestIoU >= AGREE_IOU;
    findings.push({
      kind: agreed ? 'agreed' : 'pose-off',
      label,
      detection,
      iou: bestIoU,
      deviation: agreed ? null : deviation,
    });
  }

  labels.forEach((label, index) => {
    if (takenLabels.has(index)) return;
    findings.push({ kind: 'missed', label, detection: null, iou: null, deviation: null });
  });

  const counts: Record<FindingKind, number> = {
    agreed: 0,
    'pose-off': 0,
    missed: 0,
    phantom: 0,
    duplicate: 0,
  };
  for (const finding of findings) counts[finding.kind]++;

  return {
    filename,
    labeledComplete,
    labels,
    detections,
    findings,
    counts,
    disagreements:
      counts['pose-off'] + counts.missed + counts.phantom + counts.duplicate,
    worstConfidence: detections.length
      ? Math.min(...detections.map(detection => detection.confidence))
      : null,
  };
}

/**
 * A rect around both sides of a finding, so a box far from its label is still
 * in view. Padded, shaped and clamped as {@link boundsAround} does.
 */
export function findingBounds(
  finding: Finding,
  dpt: number,
  frame: Frame,
  aspect = 1.75
): Rect {
  const points: Point[] = [];
  if (finding.label) points.push(finding.label.p0, finding.label.p1);
  if (finding.detection) points.push(...boxCorners(finding.detection));
  return boundsAround(points, dpt, frame, aspect);
}

/**
 * A rect around `points`, padded by car widths, grown to `aspect`, its width
 * over its height, and clamped to `frame`.
 */
export function boundsAround(
  points: readonly Point[],
  dpt: number,
  frame: Frame,
  aspect = 1.75
): Rect {
  const width = carWidthPx(dpt);
  const xs = points.map(p => p.x);
  const ys = points.map(p => p.y);
  const centreX = (Math.min(...xs) + Math.max(...xs)) / 2;
  const centreY = (Math.min(...ys) + Math.max(...ys)) / 2;

  const pad = width * 1.6;
  let halfWidth = Math.max((Math.max(...xs) - Math.min(...xs)) / 2 + pad, width * 2.5);
  let halfHeight = Math.max((Math.max(...ys) - Math.min(...ys)) / 2 + pad, width * 1.5);
  if (halfWidth / halfHeight < aspect) halfWidth = halfHeight * aspect;
  else halfHeight = halfWidth / aspect;

  // Moved inside the frame, then clipped where it is larger than the frame.
  const x = Math.max(0, Math.min(centreX - halfWidth, frame.width - halfWidth * 2));
  const y = Math.max(0, Math.min(centreY - halfHeight, frame.height - halfHeight * 2));
  return {
    x,
    y,
    width: Math.min(halfWidth * 2, frame.width - x),
    height: Math.min(halfHeight * 2, frame.height - y),
  };
}

export function describeFinding(finding: Finding): string {
  switch (finding.kind) {
    case 'missed':
      return 'No box over a labelled car';
    case 'phantom':
      return `Box over no label — ${percent(finding.detection!.confidence)} confident`;
    case 'duplicate':
      return (
        `Second box on a car already found — ${percent(finding.detection!.confidence)} ` +
        `confident, IoU ${finding.iou!.toFixed(2)} with the same label`
      );
    case 'agreed':
      return `Agrees — ${percent(finding.detection!.confidence)} confident, IoU ${finding.iou!.toFixed(2)}`;
    case 'pose-off': {
      const { angleDeg, lengthRatio, offsetWidths } = finding.deviation!;
      const parts: string[] = [];
      if (angleDeg >= 1) parts.push(`${angleDeg.toFixed(0)}° off axis`);
      if (Math.abs(lengthRatio - 1) >= 0.05) {
        const direction = lengthRatio < 1 ? 'short' : 'long';
        parts.push(`${direction} by ${Math.round(Math.abs(lengthRatio - 1) * 100)}%`);
      }
      if (offsetWidths >= 0.1) parts.push(`slid ${offsetWidths.toFixed(1)} widths`);
      const how = parts.length > 0 ? parts.join(', ') : 'overlaps only partly';
      return `${how} — IoU ${finding.iou!.toFixed(2)}`;
    }
  }
}

function percent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}

export const KIND_LABEL: Readonly<Record<FindingKind, string>> = {
  agreed: 'Agreed',
  'pose-off': 'Pose off',
  missed: 'Missed car',
  phantom: 'Phantom box',
  duplicate: 'Duplicate box',
};

/** `rr-viewer` takes these as values for its ink, so they cannot come from a stylesheet. */
export const KIND_COLOR: Readonly<Record<FindingKind, string>> = {
  agreed: '#4caf50',
  'pose-off': '#ffb300',
  missed: '#ef5350',
  phantom: '#ab47bc',
  duplicate: '#42a5f5',
};
