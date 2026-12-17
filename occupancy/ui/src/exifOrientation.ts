/**
 * A JPEG's EXIF orientation tag: reading it, and setting it to 1 (`SPEC.md` §
 * Images). Only the tag's value changes; the pixels are not encoded again.
 */

const ORIENTATION_TAG = 0x0112;

/** The TIFF field type of a two-byte value. */
const SHORT = 3;

/** The one value that means "display the stored array as it is". */
export const ORIENTATION_NONE = 1;

/** "Exif\0\0", the identifier of the `APP1` segment that carries the IFDs. */
const EXIF_ID = [0x45, 0x78, 0x69, 0x66, 0x00, 0x00];

interface TagSite {
  /** Offset of the two-byte value from the start of the JPEG. */
  readonly offset: number;
  /** The IFD's byte order — `II` rather than `MM`. */
  readonly intel: boolean;
}

function view(bytes: Uint8Array): DataView {
  return new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
}

/**
 * The orientation value in one `APP1` segment's body, or `undefined` when it is
 * not EXIF, has no such entry, or is malformed. Every offset is checked against
 * `end`: the file is the user's, and a truncated header must not be read past
 * its segment.
 */
function orientationInApp1(bytes: Uint8Array, start: number, end: number): TagSite | undefined {
  const tiff = start + EXIF_ID.length;
  if (tiff + 8 > end) return undefined;
  if (EXIF_ID.some((byte, i) => bytes[start + i] !== byte)) return undefined;

  const data = view(bytes);
  const order = data.getUint16(tiff);
  if (order !== 0x4949 && order !== 0x4d4d) return undefined;
  const intel = order === 0x4949;
  if (data.getUint16(tiff + 2, intel) !== 0x002a) return undefined;

  const ifd = tiff + data.getUint32(tiff + 4, intel);
  if (ifd + 2 > end) return undefined;
  const fields = data.getUint16(ifd, intel);
  if (ifd + 2 + fields * 12 > end) return undefined;

  for (let i = 0; i < fields; i++) {
    const field = ifd + 2 + i * 12;
    if (data.getUint16(field, intel) !== ORIENTATION_TAG) continue;
    // A value too wide for the field is stored elsewhere, and the field holds its offset.
    if (data.getUint16(field + 2, intel) !== SHORT) return undefined;
    if (data.getUint32(field + 4, intel) !== 1) return undefined;
    return { offset: field + 8, intel };
  }
  return undefined;
}

/**
 * Where `bytes` keeps its EXIF orientation value, or `undefined` when it has
 * none. XMP also comes in an `APP1`, and may come first. The thumbnail's IFD is
 * not read: its orientation is not the image's.
 */
function orientationSite(bytes: Uint8Array): TagSite | undefined {
  if (bytes[0] !== 0xff || bytes[1] !== 0xd8) return undefined;
  const data = view(bytes);

  let at = 2;
  while (at + 4 <= bytes.length) {
    if (bytes[at] !== 0xff) return undefined;
    const marker = bytes[at + 1];
    // A fill byte before a marker, then the markers that carry no payload.
    if (marker === 0xff) {
      at += 1;
      continue;
    }
    if (marker === 0x01 || (marker >= 0xd0 && marker <= 0xd8)) {
      at += 2;
      continue;
    }
    // `SOS` begins entropy-coded data and `EOI` ends the image: no segment follows.
    if (marker === 0xda || marker === 0xd9) return undefined;

    const length = data.getUint16(at + 2);
    if (length < 2 || at + 2 + length > bytes.length) return undefined;
    if (marker === 0xe1) {
      const site = orientationInApp1(bytes, at + 4, at + 2 + length);
      if (site) return site;
    }
    at += 2 + length;
  }
  return undefined;
}

/** The EXIF orientation of `bytes`, or `undefined` when it carries no tag. */
export function readExifOrientation(bytes: Uint8Array): number | undefined {
  const site = orientationSite(bytes);
  return site && view(bytes).getUint16(site.offset, site.intel);
}

/**
 * `bytes` with the EXIF orientation set to {@link ORIENTATION_NONE}: a copy, or
 * `bytes` itself when there is nothing to change. A PNG is returned as it is,
 * and its `eXIf` chunk is out of scope (rails49/occupancy#255).
 */
export function clearExifOrientation(bytes: Uint8Array): Uint8Array {
  const site = orientationSite(bytes);
  if (!site) return bytes;
  if (view(bytes).getUint16(site.offset, site.intel) === ORIENTATION_NONE) return bytes;

  const stored = bytes.slice();
  view(stored).setUint16(site.offset, ORIENTATION_NONE, site.intel);
  return stored;
}
