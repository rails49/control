import { calibrationFit, type ManifestData } from '@rails49/r49';

/**
 * Layout metadata an archive lacks or has wrong, which the settings dialog stays
 * open for. It is required here and optional in the schema, so an archive
 * without it still opens (ADR 0015 for the camera height).
 */
export interface MissingRequirement {
  /** Stable, to match on. `message` may be reworded. */
  readonly field: 'name' | 'camera_height_mm';
  /** One sentence saying what to supply. */
  readonly message: string;
}

/**
 * What the layout still lacks, or a camera height that is not above every
 * calibration point, in the order of the settings dialog's fields. Empty with no
 * manifest. `scale` is never missing: the schema requires it.
 */
export function missingLayoutMetadata(
  manifest: ManifestData | null | undefined,
): MissingRequirement[] {
  if (!manifest) return [];
  const { layout } = manifest;
  const missing: MissingRequirement[] = [];

  if (!layout.name?.trim()) {
    missing.push({
      field: 'name',
      message: 'Give the layout a name — it identifies the archive wherever it is listed.',
    });
  }

  const h = layout.calibration?.camera_height_mm;
  if (h === undefined) {
    missing.push({
      field: 'camera_height_mm',
      message:
        'Measure the camera height above layout zero, in mm. Scale varies with height, ' +
        'so without it DPT describes only the plane the calibration points sit on.',
    });
  } else {
    // With every point at one height the fit residual shows no wrong height or
    // unit. This check does where a point is at or above the height typed.
    const fit = calibrationFit(manifest);
    if (!fit.cameraHeightFits) {
      const tallest = Math.max(
        ...fit.leftOut.filter(l => l.reason === 'above-camera').map(l => l.point.world.z),
      );
      missing.push({
        field: 'camera_height_mm',
        message:
          `The camera must be above the layout: ${formatMM(h)} is not more than the ` +
          `tallest calibration point at ${formatMM(tallest)}. Check the units.`,
      });
    }
  }

  return missing;
}

function formatMM(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(1)} mm`;
}
