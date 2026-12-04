/* WCAG contrast, the same maths as curbcut/dom.py (tests/test_parity.py keeps them equal). The page
   uses it to show the ratio live while the brand owner tries colours. */
function hexRgb(h) { h = h.replace("#", ""); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); }
function luminance(h) {
  const [r, g, b] = hexRgb(h).map(c => { c = c / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a, b) {
  const la = luminance(a), lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}
if (typeof module !== "undefined") module.exports = { contrast, luminance };
