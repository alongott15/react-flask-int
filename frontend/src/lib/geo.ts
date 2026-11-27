const R = 6371008.8;

export function haversine(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dp = p2 - p1;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
}

export function decodePolyline(encoded: string, precision = 5): [number, number][] {
  const factor = 10 ** precision;
  const out: [number, number][] = [];
  let index = 0, lat = 0, lon = 0;
  while (index < encoded.length) {
    const vals: number[] = [];
    for (let k = 0; k < 2; k++) {
      let shift = 0, result = 0, b: number;
      do {
        if (index >= encoded.length) return out;
        b = encoded.charCodeAt(index++) - 63;
        result |= (b & 0x1f) << shift;
        shift += 5;
      } while (b >= 0x20);
      vals.push(result & 1 ? ~(result >> 1) : result >> 1);
    }
    lat += vals[0];
    lon += vals[1];
    out.push([lat / factor, lon / factor]);
  }
  return out;
}

/** Project lat/lon points into an SVG box (equirectangular, aspect-correct). */
export function projectRoute(coords: [number, number][], w: number, h: number, pad = 8): [number, number][] {
  if (coords.length === 0) return [];
  const lat0 = (coords.reduce((s, c) => s + c[0], 0) / coords.length) * (Math.PI / 180);
  const xs = coords.map((c) => c[1] * Math.cos(lat0));
  const ys = coords.map((c) => c[0]);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const spanX = maxX - minX || 1e-9, spanY = maxY - minY || 1e-9;
  const scale = Math.min((w - pad * 2) / spanX, (h - pad * 2) / spanY);
  const offX = (w - spanX * scale) / 2, offY = (h - spanY * scale) / 2;
  return coords.map((_, i) => [offX + (xs[i] - minX) * scale, h - (offY + (ys[i] - minY) * scale)]);
}
