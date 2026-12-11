// The 3D view's temperature colours (v0.10): the same scale as the field chart, one hue from light to dark as it
// gets hotter, mixed in OKLab as CSS color-mix does, so the 3D view and the charts agree.

type RGB = [number, number, number];

export function parseHex(hex: string): RGB | null {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return null;
  const h = m[1].length === 3 ? [...m[1]].map((c) => c + c).join("") : m[1];
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as RGB;
}

const toLinear = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toGamma = (c: number) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

function toOklab([r, g, b]: RGB): RGB {
  const [R, G, B] = [r, g, b].map(toLinear);
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

function fromOklab([L, a, b]: RGB): RGB {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const rgb = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return rgb.map((c) => Math.min(1, Math.max(0, toGamma(c)))) as RGB;
}

/** color-mix(in oklab, hue p, base): p from 0 to 1. */
export function mix(hue: RGB, base: RGB, p: number): RGB {
  const a = toOklab(hue);
  const b = toOklab(base);
  return fromOklab([0, 1, 2].map((i) => a[i] * p + b[i] * (1 - p)) as RGB);
}

export interface Scale {
  lo: number;
  hi: number;
  /** sRGB, 0–1, for a temperature; grey for none. */
  rgb(T: number | null): RGB;
  css(T: number | null): string;
}

/** The field chart's scale: 8 % of the hue at the coolest, all of it at the hottest. */
export function scale(lo: number, hi: number, hue: RGB, base: RGB, none: RGB): Scale {
  const rgb = (T: number | null): RGB => {
    if (T === null || !Number.isFinite(T)) return none;
    const share = hi > lo ? Math.min(1, Math.max(0, (T - lo) / (hi - lo))) : 1;
    return mix(hue, base, 0.08 + 0.92 * share);
  };
  const css = (T: number | null) => {
    const [r, g, b] = rgb(T);
    return `rgb(${Math.round(r * 255)}, ${Math.round(g * 255)}, ${Math.round(b * 255)})`;
  };
  return { lo, hi, rgb, css };
}

/** The page's colours, read from its CSS variables (light or dark theme); fallbacks for tests. */
export function pageColours(el: Element | null): { hue: RGB; base: RGB; none: RGB; text: RGB; coolant: RGB } {
  const cs = el ? getComputedStyle(el) : null;
  const get = (name: string, fallback: string) => parseHex(cs?.getPropertyValue(name) || "") ?? parseHex(fallback)!;
  return {
    hue: get("--series-2", "#eb6834"),
    base: get("--surface-1", "#fcfcfb"),
    none: get("--grid", "#e1e0d9"),
    text: get("--text-primary", "#0b0b0b"),
    coolant: get("--series-1", "#2a78d6"),
  };
}
