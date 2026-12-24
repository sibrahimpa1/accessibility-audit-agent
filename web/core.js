/* The audit, the gate, the planner and the report rules in the browser: a port of curbcut/dom.py,
   rules.py, audit.py, focus.py, gate.py, plan.py, exceptions.py and report.py, so every change in the
   demo is audited for real. tests/test_parity.py runs both on the same input and compares. */
(function (root, make) {
  if (typeof module !== "undefined") module.exports = make(require("./contrast.js"));
  else root.Core = make({ contrast });
})(typeof self !== "undefined" ? self : this, function (C) {
  "use strict";
  const contrast = C.contrast;
  let K = null; // tables written by Python: rules, people, journey, wcag, grounds, videos, order, domain, brand
  const init = tables => { K = tables; };
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const squash = s => s.split(/\s+/).filter(Boolean).join(" ");
  const cmp = (a, b) => { // like Python tuples
    if (Array.isArray(a)) { for (let i = 0; i < Math.min(a.length, b.length); i++) { const c = cmp(a[i], b[i]); if (c) return c; } return a.length - b.length; }
    if (typeof a === "boolean") { a = +a; b = +b; }
    return a < b ? -1 : a > b ? 1 : 0;
  };
  const sorted = (xs, key) => xs.map((x, i) => [key ? key(x) : x, i, x]).sort((a, b) => cmp(a[0], b[0]) || a[1] - b[1]).map(t => t[2]);
  const uniq = xs => Array.from(new Set(xs));
  const g = x => String(+(+x).toPrecision(6)); // Python's :g

  // ---- dom.py -----------------------------------------------------------------------------------
  const VOID = new Set("meta link img input br hr source track area col wbr base embed param".split(" "));
  const MAX_DEPTH = 256;
  const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0", copy: "©", pound: "£", euro: "€", hellip: "…", ndash: "–", mdash: "—", rsquo: "’", lsquo: "‘", ldquo: "“", rdquo: "”", times: "×", minus: "−" };
  const unescape = s => s.replace(/&(?:#(\d+)|#[xX]([0-9a-fA-F]+)|(\w+));/g, (m, d, h, n) => d ? String.fromCodePoint(+d) : h ? String.fromCodePoint(parseInt(h, 16)) : n in ENT ? ENT[n] : m);
  function mk(tag, attrs, raw, parent) { return { tag, attrs, raw, parent, children: [], text: "", idx: 0 }; }
  const get = (n, k) => (k in n.attrs ? n.attrs[k] : null);
  const classes = n => (n.attrs.class || "").split(/\s+/).filter(Boolean);
  function ancestors(n) { const o = []; for (let a = n.parent; a; a = a.parent) o.push(a); return o; }
  function walk(n) { const o = []; (function go(x) { o.push(x); x.children.forEach(go); })(n); return o; }
  const allText = n => squash([n.text].concat(n.children.map(allText)).join(" "));
  function parse(html) {
    const rootNode = mk("#root", Object.create(null), "", null);
    let cur = rootNode, n = 0, depth = 0, i = 0;
    const tagRe = /<([a-zA-Z][^\s/>]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/y, endRe = /<\/([a-zA-Z][^\s>]*)[^>]*>/y;
    while (i < html.length) {
      const lt = html.indexOf("<", i);
      if (lt < 0) { cur.text += unescape(html.slice(i)); break; }
      if (lt > i) cur.text += unescape(html.slice(i, lt));
      i = lt;
      if (html.startsWith("<!--", i)) { const e = html.indexOf("-->", i + 4); i = e < 0 ? html.length : e + 3; continue; }
      if (html[i + 1] === "!" || html[i + 1] === "?") { const e = html.indexOf(">", i); i = e < 0 ? html.length : e + 1; continue; }
      endRe.lastIndex = i;
      let m = endRe.exec(html);
      if (m) {
        i = endRe.lastIndex;
        let x = cur, up = 1;
        while (x && x.tag !== m[1].toLowerCase()) { x = x.parent; up++; }
        if (x && x.parent) { cur = x.parent; depth -= up; }
        continue;
      }
      tagRe.lastIndex = i;
      m = tagRe.exec(html);
      if (!m) { cur.text += "<"; i++; continue; }
      i = tagRe.lastIndex;
      const tag = m[1].toLowerCase(), attrs = Object.create(null), selfClose = /\/\s*$/.test(m[2]);
      for (const a of m[2].matchAll(/([^\s/>=]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]*))?/g)) {
        attrs[a[1].toLowerCase()] = a[2] == null ? null : unescape(/^["']/.test(a[2]) ? a[2].slice(1, -1) : a[2]);
      }
      const node = mk(tag, attrs, m[0], cur);
      node.idx = ++n; node.at = lt;
      cur.children.push(node);
      if (!VOID.has(tag) && !selfClose && depth < MAX_DEPTH) { cur = node; depth++; }
      if ((tag === "script" || tag === "style") && !selfClose) {
        const e = html.toLowerCase().indexOf("</" + tag, i), end = e < 0 ? html.length : e;
        cur.text += html.slice(i, end); i = end;
      }
    }
    return rootNode;
  }

  /* The page with each element's number on it, for the frame. Event handlers become inert data. */
  function numbered(html) {
    let out = "", at = 0;
    walk(parse(html)).slice(1).forEach(n => {
      const end = n.at + n.raw.length;
      out += html.slice(at, n.at) + n.raw.replace(/^<([^\s/>]+)/, `<$1 data-n="${n.idx}"`).replace(/\son(\w+)\s*=/gi, " data-on$1=");
      at = end;
    });
    return out + html.slice(at);
  }

  const UA_SIZE = { h1: 2, h2: 1.5, h3: 1.17, h5: 0.83, h6: 0.67, small: 0.8333 };
  const UA_BOLD = new Set("h1 h2 h3 h4 h5 h6 b strong th".split(" "));
  const SIZE_WORDS = { "xx-small": 9, "x-small": 10, small: 13, medium: 16, large: 18, "x-large": 24, "xx-large": 32 };
  const UNSET = new Set(["inherit", "initial", "unset", "revert", "transparent", "none", ""]);
  function blocks(css) {
    const out = []; let depth = 0, start = 0, pre = "";
    for (let i = 0; i < css.length; i++) {
      const ch = css[i];
      if (ch === "{") { if (depth === 0) { pre = css.slice(start, i); start = i + 1; } depth++; }
      else if (ch === "}" && depth) { depth--; if (depth === 0) { out.push([pre.trim(), css.slice(start, i)]); start = i + 1; } }
      else if (ch === ";" && depth === 0) start = i + 1;
    }
    return out;
  }
  function parseCss(css) {
    const rules = [], names = {};
    blocks(css.replace(/\/\*[\s\S]*?\*\//g, "")).forEach(([sel, body]) => {
      if (sel.startsWith("@")) return;
      const normal = {}, strong = {};
      body.split(";").forEach(decl => {
        const c = decl.indexOf(":"); if (c < 0) return;
        let k = decl.slice(0, c).trim().toLowerCase(); const v = decl.slice(c + 1).trim();
        if (k === "background-color") k = "background";
        const m = /\s*!\s*important$/i.exec(v);
        (m ? strong : normal)[k] = m ? v.slice(0, m.index) : v;
      });
      sel.split(",").forEach(s => {
        s = squash(s.replace(/>/g, " > "));
        if (s === ":root" || s === "html") Object.keys(normal).forEach(k => { if (k.startsWith("--")) names[k] = normal[k]; });
        if (Object.keys(normal).length || !Object.keys(strong).length) rules.push({ sel: s, props: normal, important: false });
        if (Object.keys(strong).length) rules.push({ sel: s, props: strong, important: true });
      });
    });
    if (Object.keys(names).length) rules.forEach(r => Object.keys(r.props).forEach(k => {
      let v = r.props[k];
      for (let i = 0; i < 5 && v.includes("var("); i++) v = v.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*))?\)/g, (m, a, b) => a in names ? names[a] : b || "none");
      r.props[k] = v;
    }));
    return rules;
  }
  const SIMPLE = /^([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)$/;
  function matches(n, simple) {
    const m = SIMPLE.exec(simple);
    if (!m || !simple) return false;
    if (m[1] && m[1] !== "*" && n.tag !== m[1].toLowerCase()) return false;
    for (const p of (m[2] || "").matchAll(/([.#])([\w-]+)|\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]/g)) {
      const ok = p[1] === "." ? classes(n).includes(p[2]) : p[1] === "#" ? n.attrs.id === p[2] : p[3] in n.attrs && (!p[4] || n.attrs[p[3]] === p[4]);
      if (!ok) return false;
    }
    return true;
  }
  function selectorMatches(n, sel) {
    const parts = sel.split(/\s+/).filter(Boolean);
    if (!parts.length || !matches(n, parts[parts.length - 1])) return false;
    const anc = ancestors(n); let i = parts.length - 2;
    while (i >= 0) {
      if (parts[i] === ">") { i--; if (i < 0 || !anc.length || !matches(anc[0], parts[i])) return false; }
      else { while (anc.length && !matches(anc[0], parts[i])) anc.shift(); if (!anc.length) return false; }
      anc.shift(); i--;
    }
    return true;
  }
  const count = (s, re) => (s.match(re) || []).length;
  const specificity = s => [count(s, /#[\w-]+/g), count(s, /\.[\w-]+|\[/g), count(s, /(?:^|[\s>])[a-zA-Z]/g)];
  function ownStyle(n, rules) {
    if (n._st && n._rules === rules) return n._st;
    const hits = rules.map((r, i) => ({ r, k: [specificity(r.sel), i] })).filter(h => !h.r.sel.includes(":") && selectorMatches(n, h.r.sel));
    const out = {};
    const put = h => Object.keys(h.r.props).forEach(k => { out[k] = [h.r.props[k], h.r.sel]; });
    sorted(hits.filter(h => !h.r.important), h => h.k).forEach(put);
    (get(n, "style") || "").split(";").forEach(d => {
      const c = d.indexOf(":"); if (c < 0) return;
      let k = d.slice(0, c).trim().toLowerCase(); if (k === "background-color") k = "background";
      out[k] = [d.slice(c + 1).trim(), "style attribute"];
    });
    sorted(hits.filter(h => h.r.important), h => h.k).forEach(put);
    n._st = out; n._rules = rules;
    return out;
  }
  function cssSize(value, parent) {
    const v = value.trim().toLowerCase();
    if (v in SIZE_WORDS) return SIZE_WORDS[v];
    const m = /^(\d*\.?\d+)(px|rem|em|%|pt)$/.exec(v);
    if (!m) return parent;
    const x = parseFloat(m[1]);
    return { px: x, rem: x * 16, em: x * parent, "%": x * parent / 100, pt: x * 4 / 3 }[m[2]];
  }
  function cssWeight(value, parent) {
    const v = value.trim().toLowerCase();
    return { bold: 700, normal: 400, bolder: 700, lighter: 400 }[v] || (/^\d{1,4}$/.test(v) ? parseInt(v, 10) : parent);
  }
  function computed(n, rules) {
    const chain = [n].concat(ancestors(n).filter(a => a.tag !== "#root")), styles = chain.map(x => ownStyle(x, rules));
    let size = 16, weight = 400;
    for (let i = chain.length - 1; i >= 0; i--) {
      const ua = UA_SIZE[chain[i].tag] || 1, st = styles[i];
      size *= ua;
      if (UA_BOLD.has(chain[i].tag)) weight = 700;
      if ("font-size" in st) size = cssSize(st["font-size"][0], size / ua);
      if ("font-weight" in st) weight = cssWeight(st["font-weight"][0], weight);
    }
    const first = (prop, dflt) => {
      for (const st of styles) if (prop in st && !UNSET.has(st[prop][0].trim().toLowerCase())) return [parseColour(st[prop][0]), st[prop][1]];
      return [dflt, "browser default"];
    };
    return { color: first("color", "#000000"), background: first("background", "#ffffff"), size, weight };
  }
  const rendered = (n, rules) => [n].concat(ancestors(n)).every(x => !("hidden" in x.attrs) && (ownStyle(x, rules).display || [""])[0].trim() !== "none");
  const NAMED = { black: "#000000", white: "#ffffff", red: "#ff0000", green: "#008000", blue: "#0000ff", gray: "#808080", grey: "#808080", silver: "#c0c0c0", navy: "#000080", teal: "#008080", maroon: "#800000", orange: "#ffa500", yellow: "#ffff00", purple: "#800080", lightgray: "#d3d3d3", lightgrey: "#d3d3d3", darkgray: "#a9a9a9", darkgrey: "#a9a9a9", dimgray: "#696969", dimgrey: "#696969", whitesmoke: "#f5f5f5" };
  const hexRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const roundEven = x => { const f = Math.floor(x), d = x - f; return d < 0.5 ? f : d > 0.5 ? f + 1 : f % 2 ? f + 1 : f; };
  const rgbHex = c => "#" + c.map(x => Math.max(0, Math.min(255, roundEven(x))).toString(16).padStart(2, "0")).join("");
  function parseColour(v) {
    v = v.trim().toLowerCase();
    if (Object.prototype.hasOwnProperty.call(NAMED, v)) return NAMED[v];
    if (/^#[0-9a-f]{3}$/.test(v)) return "#" + v.slice(1).split("").map(c => c + c).join("");
    if (/^#[0-9a-f]{6}$/.test(v)) return v;
    const m = /^rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})\s*(?:[,/]\s*(1|1\.0+|100%)\s*)?\)$/.exec(v);
    return m ? rgbHex(m.slice(1, 4).map(Number)) : null;
  }
  const validHex = v => { if (typeof v !== "string" || !/^#[0-9a-fA-F]{6}$/.test(v)) throw new Error("Write a colour as # and six hex digits."); return v.toLowerCase(); };
  const largeText = (size, weight) => size >= 24 || (size >= 18.66 && weight >= 700);
  function nearestPassing(fg, bg, target) {
    let best = null; const f = hexRgb(fg);
    [[0, 0, 0], [255, 255, 255]].forEach(end => {
      for (let step = 1; step <= 100; step++) {
        const t = step / 100, c = rgbHex(f.map((x, i) => x + (end[i] - x) * t));
        if (contrast(c, bg) >= target) { if (!best || t < best[1]) best = [c, t]; break; }
      }
    });
    return best ? best[0] : null;
  }

  // ---- rules.py ---------------------------------------------------------------------------------
  const NATIVE = new Set(["button", "input", "select", "textarea"]), DELEGATES = new Set(["html", "body", "form", "label", "main"]);
  const RANK = { critical: 4, serious: 3, moderate: 2, minor: 1 };
  const GENERIC = new Set(["read more", "click here", "here", "more", "learn more", "find out more", "this page"]);
  function tabindex(n) { const v = (get(n, "tabindex") || "").trim(); return /^-?\d{1,5}$/.test(v) ? parseInt(v, 10) : null; }
  function focusable(n) {
    const ti = tabindex(n);
    if ((ti !== null && ti < 0) || (NATIVE.has(n.tag) && "disabled" in n.attrs)) return false;
    if (ti !== null) return true;
    if (n.tag === "a") return get(n, "href") !== null;
    return NATIVE.has(n.tag) && get(n, "type") !== "hidden";
  }
  function name(n, rootNode) {
    const label = (get(n, "aria-label") || "").trim(); if (label) return label;
    const by = get(n, "aria-labelledby");
    if (by) {
      const refs = {}; walk(rootNode).forEach(x => { const id = get(x, "id"); if (id && by.split(/\s+/).includes(id)) refs[id] = allText(x); });
      const t = by.split(/\s+/).map(i => refs[i]).filter(Boolean).join(" "); if (t) return t;
    }
    if (n.tag === "img") return (get(n, "alt") || "").trim();
    if (n.tag === "input" || n.tag === "select" || n.tag === "textarea") {
      const id = get(n, "id");
      if (id) { const l = walk(rootNode).find(x => x.tag === "label" && get(x, "for") === id); if (l) return allText(l); }
      const wrap = ancestors(n).find(a => a.tag === "label");
      return wrap ? allText(wrap) : (get(n, "title") || "").trim();
    }
    const parts = [n.text];
    walk(n).slice(1).forEach(c => parts.push(c.tag === "img" ? get(c, "alt") || "" : get(c, "aria-label") || c.text));
    return squash(parts.join(" ")) || (get(n, "title") || "").trim();
  }
  const px = v => { const m = /^([\d.]+)px/.exec(v || ""); return m ? parseFloat(m[1]) : null; };
  const clip = (s, n) => Array.from(s).slice(0, n).join("");
  function checkPage(path, html, cssRules) {
    const rootNode = parse(html), rules = cssRules, all = walk(rootNode), out = [];
    const add = (rule, node, sig, evidence, extra) => {
      const [sc, level, impact, , , people] = K.rules[rule];
      out.push(Object.assign({ rule, path, sc, level, impact, people, sig, evidence, node: node ? node.idx : 0, snippet: node ? node.raw : sig }, extra));
    };
    const htmlEl = all.find(n => n.tag === "html");
    if (htmlEl && !(get(htmlEl, "lang") || "").trim()) add("html-lang", htmlEl, htmlEl.raw, "<html> has no lang attribute");
    const title = all.find(n => n.tag === "title");
    if (!title || !allText(title)) add("document-title", htmlEl, "<title> missing", "no <title> in <head>", { snippet: "<title>" });
    all.filter(n => n.tag === "meta" && get(n, "name") === "viewport").forEach(m => {
      const content = (get(m, "content") || "").replace(/ /g, ""), ms = /maximum-scale=([\d.]+)/.exec(content);
      if (content.includes("user-scalable=no") || (ms && parseFloat(ms[1]) < 2)) add("meta-viewport", m, m.raw, `viewport content="${get(m, "content")}"`);
    });
    let last = 0;
    all.forEach(n => {
      if (/^h[1-6]$/.test(n.tag)) {
        const lvl = +n.tag[1];
        if (last && lvl > last + 1) add("heading-order", n, n.raw + allText(n), `<${n.tag}> "${allText(n)}" follows an <h${last}>`);
        last = lvl;
      }
      if (n.tag === "img") {
        const alt = get(n, "alt");
        if (alt === null) add("image-alt", n, n.raw, `${get(n, "src")} has no alt attribute`);
        else if (/\.(jpe?g|png|gif|svg|webp)$|^(img|dsc|image)[_-]?\d+/i.test(alt.trim())) add("image-alt", n, n.raw, `alt is the file name "${alt}"`);
        else if (/^(image|picture|photo) of\b/i.test(alt.trim())) add("image-alt", n, n.raw, `alt starts with "${alt.trim().split(/\s+/)[0]} of", which the screen reader already says`);
      }
      if (n.tag === "a" && get(n, "href") !== null) {
        const nm = name(n, rootNode);
        if (!nm) add("link-name", n, get(n, "class") ? n.raw.replace(/href="[^"]*"/g, 'href="…"') : n.raw, `link to ${get(n, "href")} has no text, alt or aria-label`);
        else if (GENERIC.has(nm.toLowerCase().replace(/^[ .]+|[ .]+$/g, ""))) add("link-purpose", n, `link text "${nm}"`, `link text "${nm}" (goes to ${get(n, "href")})`);
      }
      if (n.tag === "button" && !name(n, rootNode)) add("button-name", n, n.raw, "icon-only button with no text, aria-label or title");
      if (["input", "select", "textarea"].includes(n.tag) && !["hidden", "submit", "button"].includes(get(n, "type")) && !name(n, rootNode)) {
        const ph = get(n, "placeholder");
        add("label", n, n.raw.replace(/(name|placeholder)="[^"]*"/g, '$1="…"'), "no <label>, aria-label or title" + (ph ? `; only a placeholder "${ph}"` : ""));
      }
      if (get(n, "onclick") !== null && !NATIVE.has(n.tag) && !DELEGATES.has(n.tag) && tabindex(n) === null && !focusable(n)) {
        add("keyboard", n, n.raw, `<${n.tag}> with onclick="${get(n, "onclick")}" has no tabindex, role or key handler`);
      }
      if (n.tag === "button" || n.tag === "a") {
        const st = ownStyle(n, rules);
        const size = k => { const v = [k, "min-" + k].filter(x => x in st).map(x => px(st[x][0])).filter(x => x !== null); return v.length ? Math.max(...v) : null; };
        const w = size("width"), h = size("height");
        if ((w !== null && w < 24) || (h !== null && h < 24)) {
          const src = st[["width", "min-width", "height", "min-height"].find(k => k in st)][1];
          add("target-size", n, src, `${w === null ? "auto" : g(w)} × ${h === null ? "auto" : g(h)} px target (needs at least 24 × 24)`, { css: src });
        }
      }
      if (n.tag === "table" && !walk(n).some(c => c.tag === "th")) add("table-headers", n, n.raw, "no <th> cells; the first row is styled as headers but marked up as data");
      if (n.tag === "video" && !walk(n).some(c => c.tag === "track" && ["captions", "subtitles"].includes(get(c, "kind")))) add("video-caption", n, n.raw, `${get(n, "src")} has no <track kind="captions">`);
      if (get(n, "aria-hidden") === "true") walk(n).slice(1).filter(focusable).forEach(c => add("aria-hidden-focus", c, c.raw, `${c.raw} sits inside aria-hidden="true" but can still take focus`));
      if (n.text.trim() && !["title", "option", "script", "style"].includes(n.tag) && ![n].concat(ancestors(n)).some(a => classes(a).includes("sr-only"))) {
        const cs = computed(n, rules), fg = cs.color[0], bg = cs.background[0], need = largeText(cs.size, cs.weight) ? 3 : 4.5;
        const ratio = fg && bg ? contrast(fg, bg) : null;
        if (ratio !== null && ratio < need && rendered(n, rules)) {
          add("color-contrast", n, `${cs.color[1]} {color:${fg}}`, `${ratio.toFixed(2)}:1 for "${clip(n.text.trim(), 40)}" (${g(cs.size)}px), needs ${g(need)}:1`,
            { fg, bg, ratio: +ratio.toFixed(2), need, css: cs.color[1] });
        }
      }
    });
    rules.filter(r => r.sel.endsWith(":focus") && ["none", "0"].includes((r.props.outline || "").trim())).forEach(r => {
      const base = r.sel.slice(0, r.sel.lastIndexOf(":"));
      const repl = rules.some(q => q.sel.startsWith(base + ":focus-visible") && !["none", "0"].includes(q.props.outline || "none"));
      const hits = all.filter(n => selectorMatches(n, base));
      if (hits.length && !repl) add("focus-visible", hits[0], `${r.sel}{outline:none}`, `${r.sel} {outline:none} applies to ${hits.length} element(s) here`, { css: r.sel });
    });
    return [out, rootNode];
  }

  // ---- audit.py ---------------------------------------------------------------------------------
  const IMPACT_W = { critical: 8, serious: 5, moderate: 2, minor: 1 };
  const key = f => [f.rule, f.path, f.css || f.snippet];
  const ks = f => key(f).join("\u0001");
  function runSite(web) {
    const rules = parseCss(web.css), findings = [], roots = {};
    Object.keys(web.pages).forEach(p => { const [fs, r] = checkPage(p, web.pages[p], rules); findings.push(...fs); r._css = rules; roots[p] = r; });
    return [findings, roots];
  }
  function causes(findings, nPages) {
    const groups = new Map();
    findings.forEach(f => { const k = f.rule + "\u0001" + f.sig; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(f); });
    let out = Array.from(groups.values()).map(fs => {
      const { rule, sig } = fs[0], [sc, level, impact, title, why, people] = K.rules[rule];
      const pages = sorted(uniq(fs.map(f => f.path)), p => [K.order.includes(p) ? K.order.indexOf(p) : 99, p]);
      return { rule, sc, level, impact, title, why, people, sig, pages, count: fs.length, scope: pages.length === nPages ? "sitewide" : pages.length > 1 ? "template" : "page",
        evidence: fs.map(f => f.evidence).slice(0, 6), weight: IMPACT_W[impact] * (4 + Math.min(pages.length, 9) - 1) / 4 };
    });
    out = sorted(out, c => [-c.weight, c.rule, c.sig]);
    out.forEach((c, i) => { c.id = "C" + String(i + 1).padStart(2, "0"); });
    return out;
  }
  const score = findings => Math.floor(100 * 50 / (50 + causes(findings, K.order.length).reduce((a, c) => a + c.weight, 0)) + 0.5);
  const LANDMARK = { header: "banner", nav: "navigation", main: "main", footer: "content information" };
  function screenReader(rootNode, findings) {
    const flagged = {}, lines = [];
    findings.forEach(f => (flagged[f.node] = flagged[f.node] || []).push(f.rule));
    (function visit(n) {
      if (["head", "script", "style", "svg"].includes(n.tag) || get(n, "aria-hidden") === "true") return;
      let say = null, kind = "text", nm;
      if (n.tag in LANDMARK) { say = LANDMARK[n.tag] + " landmark"; kind = "landmark"; }
      else if (/^h[1-6]$/.test(n.tag)) { say = `heading level ${n.tag[1]}, ${allText(n)}`; kind = "heading"; }
      else if (n.tag === "a" && get(n, "href") !== null) { nm = name(n, rootNode); say = nm ? "link, " + nm : "link"; kind = "link"; }
      else if (n.tag === "button") { nm = name(n, rootNode); say = nm ? nm + ", button" : "button"; kind = "control"; }
      else if (n.tag === "img") { const alt = get(n, "alt"); if (alt === "") return; say = "image, " + (alt !== null ? alt : get(n, "src").split("/").pop()); kind = "image"; }
      else if (n.tag === "input" || n.tag === "select") {
        nm = name(n, rootNode); const t = get(n, "type");
        const role = n.tag === "select" ? "combo box" : [null, "text", "email", "password"].includes(t) ? "edit text" : t;
        say = nm ? nm + ", " + role : role; kind = "control";
      } else if (n.tag === "table") {
        const w = walk(n); say = `table, ${w.filter(c => c.tag === "tr").length} rows` + (w.some(c => c.tag === "th") ? "" : ", no column headers"); kind = "table";
      } else if (n.tag === "video") { say = "video" + (walk(n).some(c => c.tag === "track") ? "" : ", no captions"); kind = "media"; }
      else if (["p", "div", "td", "th", "option"].includes(n.tag) && n.text.trim()) say = squash(n.text);
      if (say) lines.push({ say, kind, node: n.idx, rules: flagged[n.idx] || [] });
      if (["a", "button", "img", "input", "select", "h1", "h2", "h3", "h4", "h5", "h6"].includes(n.tag)) return;
      if (n.tag === "table") {
        walk(n).filter(c => c.tag === "tr").slice(0, 2).forEach(r => lines.push({ say: "row: " + r.children.filter(c => c.tag === "td" || c.tag === "th").map(allText).join(", "), kind: "row", node: r.idx, rules: [] }));
        return;
      }
      n.children.forEach(visit);
    })(walk(rootNode).find(n => n.tag === "body") || rootNode);
    return lines;
  }
  function invisible(rootNode, rules) {
    const out = new Set(), all = walk(rootNode);
    rules.filter(r => r.sel.endsWith(":focus") && ["none", "0"].includes((r.props.outline || "").trim())).forEach(r => {
      const base = r.sel.slice(0, r.sel.lastIndexOf(":"));
      if (!rules.some(q => q.sel.startsWith(base + ":focus-visible"))) all.filter(n => selectorMatches(n, base)).forEach(n => out.add(n.idx));
    });
    return out;
  }
  const LEVEL = { critical: "blocked", serious: "hard", moderate: "friction", minor: "friction" };
  const journey = findings => K.journey.map(([path, label]) => {
    const people = {};
    Object.keys(K.people).forEach(p => {
      const hits = findings.filter(f => f.path === path && f.people.includes(p));
      const worst = hits.reduce((a, f) => !a || RANK[f.impact] > RANK[a.impact] ? f : a, null);
      people[p] = { status: worst ? LEVEL[worst.impact] : "ok", rules: uniq(hits.map(f => f.rule)).sort() };
    });
    return { path, label, people };
  });
  const conformance = findings => Object.keys(K.criteria).map(sc => {
    const fs = findings.filter(f => f.sc === sc);
    return { sc, name: K.criteria[sc], status: !fs.length ? "Supports" : fs.some(f => RANK[f.impact] >= 3) ? "Does not support" : "Partially supports", pages: uniq(fs.map(f => f.path)).sort() };
  });

  // ---- focus.py ---------------------------------------------------------------------------------
  function identity(n) {
    for (const a of ["name", "id", "href", "onclick"]) if ((get(n, a) || "").trim()) return a + ":" + get(n, a).trim();
    const t = allText(n); return t ? "text:" + t : "unnamed:" + n.tag;
  }
  function stops(rootNode) {
    const rules = rootNode._css, seen = {}, on = [], off = [], hide = invisible(rootNode, rules);
    sorted(walk(rootNode), n => Math.max(tabindex(n) || 0, 0) || 1 << 20).forEach(n => {
      const reach = focusable(n), dead = !reach && get(n, "onclick") !== null && !NATIVE.has(n.tag) && !DELEGATES.has(n.tag) && tabindex(n) === null;
      if (!(reach || dead) || !rendered(n, rules)) return;
      const anc = ancestors(n), a = anc.find(x => ["header", "footer", "nav"].includes(x.tag));
      let k = (a ? a.tag : "main") + "/" + identity(n);
      seen[k] = (seen[k] || 0) + 1;
      if (seen[k] > 1) k += "~" + seen[k];
      const nm = name(n, rootNode);
      (reach ? on : off).push({ key: k, node: n.idx, label: nm || (get(n, "placeholder") || "").trim() || identity(n).replace(/^\w+:/, ""), named: !!nm, tag: n.tag,
        visible: !hide.has(n.idx), silent: [n].concat(anc).some(x => get(x, "aria-hidden") === "true") });
    });
    return [on, off];
  }
  const record = rootNode => stops(rootNode)[0].map(s => ({ key: s.key, label: s.label }));
  function keep(seq) {
    const best = seq.map(() => 1), prev = seq.map(() => -1), out = new Set();
    seq.forEach((x, i) => { for (let j = 0; j < i; j++) if (seq[j] < x && best[j] + 1 > best[i]) { best[i] = best[j] + 1; prev[i] = j; } });
    let i = best.reduce((a, b, k) => a < 0 || b > best[a] ? k : a, -1);
    while (i >= 0) { out.add(i); i = prev[i]; }
    return out;
  }
  function orderDiff(expected, rootNode) {
    const [on, off] = stops(rootNode), want = new Map(expected.map((s, i) => [s.key, i])), here = new Set(on.map(s => s.key)), out = [];
    const common = on.filter(s => want.has(s.key)), stay = keep(common.map(s => want.get(s.key)));
    common.forEach((s, i) => { if (!stay.has(i)) { const at = want.get(s.key); out.push({ kind: "moved", key: s.key, node: s.node, label: s.label, after: at ? expected[at - 1].label : null }); } });
    expected.filter(s => !here.has(s.key)).forEach(s => { const d = off.find(x => x.key === s.key); out.push({ kind: "missing", key: s.key, node: d ? d.node : 0, label: s.label, after: null }); });
    on.filter(s => !want.has(s.key)).forEach(s => out.push({ kind: "extra", key: s.key, node: s.node, label: s.label, after: null }));
    return out;
  }

  // ---- gate.py ----------------------------------------------------------------------------------
  const fileName = f => f === "css" ? "site.css" : f;
  const replaceOnce = (s, a, b) => { const i = s.indexOf(a); return i < 0 ? s : s.slice(0, i) + b + s.slice(i + a.length); };
  function headOf(web, edits) {
    const head = { pages: Object.assign({}, web.pages), css: web.css };
    edits.forEach(e => {
      const src = e.file === "css" ? head.css : head.pages[e.file];
      if (src == null || !e.before || !src.includes(e.before)) throw new Error(fileName(e.file) + " changed on main");
      if (e.file === "css") head.css = replaceOnce(src, e.before, e.after); else head.pages[e.file] = replaceOnce(src, e.before, e.after);
    });
    return head;
  }
  const words = s => new Set(s.toLowerCase().match(/[a-z0-9-]+/g) || []);
  function alike(a, b) {
    const x = words(a.snippet + " " + a.evidence), y = words(b.snippet + " " + b.evidence), both = Array.from(x).filter(w => y.has(w)).length, any = x.size + y.size - both;
    return any ? both / any : 1;
  }
  function component(f, rootNode) {
    if (f.css) return "site.css " + f.css;
    const n = walk(rootNode).find(x => x.idx === f.node), a = n && [n].concat(ancestors(n)).find(x => x.tag === "header" || x.tag === "footer");
    return a ? a.tag[0].toUpperCase() + a.tag.slice(1) : f.path;
  }
  const dropped = (now, old) => now.rule === "color-contrast" && old.ratio / old.need - now.ratio / now.need > 0.05 / now.need;
  function match(before, after) {
    const pool = new Map(), used = new Set(), rest = [], worse = [], carried = [], done = new Set();
    before.forEach((f, i) => { const k = ks(f); if (!pool.has(k)) pool.set(k, []); pool.get(k).push(i); });
    after.forEach(f => { const p = pool.get(ks(f)); if (p && p.length) { const i = p.shift(); used.add(i); (dropped(f, before[i]) ? worse : carried).push([f, before[i]]); } else rest.push(f); });
    const pairs = [];
    rest.forEach((f, k) => before.forEach((b, i) => { if (!used.has(i) && b.rule === f.rule && b.path === f.path) pairs.push([-alike(b, f), k, i]); }));
    sorted(pairs).forEach(([neg, k, i]) => {
      if (-neg < 0.5 || done.has(k) || used.has(i)) return;
      done.add(k); used.add(i); (dropped(rest[k], before[i]) ? worse : carried).push([rest[k], before[i]]);
    });
    return [rest.filter((f, k) => !done.has(k)), worse, carried, before.filter((f, i) => !used.has(i))];
  }
  function group(findings, roots, status, was) {
    const out = new Map();
    findings.forEach((f, n) => {
      const comp = component(f, roots[f.path]), k = [f.rule, f.sig, comp].join("\u0001");
      if (!out.has(k)) out.set(k, { status, rule: f.rule, sig: f.sig, component: comp, title: K.rules[f.rule][3], impact: f.impact, sc: f.sc, people: f.people, pages: [], count: 0, evidence: f.evidence, was: was ? was[n].evidence : null, node: f.node, path: f.path });
      const it = out.get(k); it.count++; if (!it.pages.includes(f.path)) it.pages.push(f.path);
    });
    return Array.from(out.values());
  }
  function suggestion(item, f, web) {
    if (item.rule === "color-contrast" && f.css) {
      const m = new RegExp(esc(f.css) + "\\{[^}]*\\}").exec(web.css), re = new RegExp("(?<![\\w-])color:\\s*" + esc(f.fg), "i");
      if (!m || !re.test(m[0])) return null;
      const to = nearestPassing(f.fg, f.bg, f.need);
      return to && { file: "css", before: m[0], after: m[0].replace(re, "color:" + to), text: `Use ${to}, the closest colour that reaches ${g(f.need)}:1` };
    }
    if (item.rule === "keyboard") {
      const m = new RegExp(esc(f.snippet) + "([^<]*)</(\\w+)>").exec(web.pages[f.path]);
      return m && { file: f.path, before: m[0], after: f.snippet.replace(/^<\w+\s*/, '<button type="button" ').trimEnd() + m[1] + "</button>", text: "Make it a button" };
    }
    return null;
  }
  function focusSuggestion(path, change, rootNode) {
    const n = walk(rootNode).find(x => x.idx === change.node);
    if (!n || (tabindex(n) || 0) <= 0) return null;
    return { file: path, before: n.raw, after: n.raw.replace(/\s+tabindex\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/g, ""), text: "Remove tabindex, so it follows the page" };
  }
  function proved(fix, web, before, max) {
    let patched; try { patched = headOf(web, [fix]); } catch (e) { return false; }
    const fs = runSite(patched)[0], m = match(before, fs);
    return !m[0].length && !m[1].length && fs.length <= max;
  }
  function evaluate(web, edits, policy, contracts, covered) {
    let head; try { head = headOf(web, edits); } catch (e) { return { verdict: "conflict", why: e.message, items: [], focus: [], fixed: [], carried: 0, journey: [], blocking: 0 }; }
    const [base, baseRoots] = runSite(web), [after, roots] = runSite(head), [fresh, worse, carried, gone] = match(base, after);
    let items = group(fresh, roots, "new").concat(group(worse.map(w => w[0]), roots, "worse", worse.map(w => w[1])));
    const cov = new Set((covered || []).map(c => c.join("\u0001"))), limit = RANK[policy.block_at];
    items.forEach(it => {
      it.excepted = cov.has(it.rule + "\u0001" + it.sig); it.blocks = RANK[it.impact] >= limit && !it.excepted;
      const f = after.filter(x => x.rule === it.rule && x.sig === it.sig && x.path === it.path && x.node === it.node).pop(), fix = suggestion(it, f, head);
      it.suggestion = fix && proved(fix, head, after, after.length - 1) ? fix : null;
    });
    items = sorted(items, i => [!i.blocks, -RANK[i.impact], i.component, i.rule]);
    const order = [];
    Object.keys(contracts || {}).forEach(path => {
      if (!roots[path]) return;
      const old = new Set(baseRoots[path] ? orderDiff(contracts[path], baseRoots[path]).map(d => d.kind + d.key) : []);
      const changes = orderDiff(contracts[path], roots[path]).filter(d => d.kind !== "extra" && !old.has(d.kind + d.key));
      if (!changes.length) return;
      const fix = changes.map(c => focusSuggestion(path, c, roots[path])).find(Boolean);
      order.push({ path, changes, blocks: policy.focus, suggestion: fix && proved(fix, head, after, after.length) ? fix : null });
    });
    const blocking = items.filter(i => i.blocks).length + order.filter(o => o.blocks).length, rank = { ok: 0, friction: 1, hard: 2, blocked: 3 };
    const j0 = journey(base), j1 = journey(after), moved = [];
    j0.forEach((b, i) => Object.keys(b.people).forEach(who => { const from = b.people[who].status, to = j1[i].people[who].status; if (rank[from] !== rank[to]) moved.push({ path: b.path, step: b.label, who, from, to }); }));
    return { verdict: blocking ? "fail" : "pass", why: null, items, focus: order, fixed: group(gone, baseRoots, "fixed"), carried: carried.length, blocking, journey: moved, score: [score(base), score(after)] };
  }

  // ---- plan.py ----------------------------------------------------------------------------------
  const bits = (mask, fixes) => fixes.reduce((a, f, n) => a + (mask >> n & 1 ? f.hours : 0), 0);
  function requirements(findings, fixes, steps) {
    const by = {}, req = {};
    fixes.forEach((fx, n) => fx.clears.forEach(i => { if (!(i in by) || fx.hours < fixes[by[i]].hours) by[i] = n; }));
    Object.keys(K.people).forEach(p => [["critical"], ["critical", "serious"]].forEach((impacts, lv) => {
      let need = 0;
      findings.forEach((f, i) => { if (steps.includes(f.path) && f.people.includes(p) && impacts.includes(f.impact)) need = !(i in by) || need === null ? null : need | 1 << by[i]; });
      req[p + (lv + 1)] = need;
    }));
    return req;
  }
  function plan(findings, cs, fixes, steps, hours, must) {
    must = must || [];
    const req = requirements(findings, fixes, steps), groups = Object.keys(K.people);
    let best = [-1, 0, 0, null];
    for (let c = 0; c < Math.pow(3, groups.length); c++) {
      const levels = groups.map((_, i) => Math.floor(c / Math.pow(3, groups.length - 1 - i)) % 3);
      let mask = 0, value = 0;
      for (let i = 0; i < groups.length && mask !== null; i++) {
        if (!levels[i]) continue;
        const m = req[groups[i] + levels[i]];
        mask = m === null ? null : mask | m; value += (must.includes(groups[i]) ? 1000 : 20) + levels[i] - 1;
      }
      if (mask === null) continue;
      const cost = bits(mask, fixes);
      if (cost <= hours && (value > best[0] || (value === best[0] && cost < best[1]))) best = [value, cost, mask, levels];
    }
    const core = best[2], done = new Set(); fixes.forEach((f, n) => { if (core >> n & 1) f.clears.forEach(i => done.add(i)); });
    const open = cs.map(c => [4 * c.weight, findings.map((f, i) => i).filter(i => findings[i].rule === c.rule && findings[i].sig === c.sig && !done.has(i))]);
    const items = [], taken = new Set();
    fixes.forEach((fx, n) => {
      if (core >> n & 1) return;
      let gain = 0; const mine = new Set(fx.clears);
      open.forEach(([w, left], k) => { if (!taken.has(k) && left.length && left.every(i => mine.has(i))) { gain += Math.trunc(w); taken.add(k); } });
      if (gain) items.push([n, Math.trunc(fx.hours * 2), gain]);
    });
    const room = Math.trunc((hours - best[1]) * 2), table = [new Array(room + 1).fill(0)];
    items.forEach(([, h, gain]) => { const prev = table[table.length - 1]; table.push(prev.map((x, r) => Math.max(x, r >= h ? prev[r - h] + gain : -1))); });
    let extra = [], r = room;
    for (let k = items.length; k > 0; k--) if (table[k][r] !== table[k - 1][r]) { extra.push(items[k - 1]); r -= items[k - 1][1]; }
    extra = sorted(extra, x => [-x[2] / x[1], x[0]]);
    const order = [], marks = []; let have = 0, spent = 0;
    let want = groups.filter((_, i) => best[3][i]).map(p => [p, 1]).concat(groups.filter((_, i) => best[3][i] === 2).map(p => [p, 2]));
    while (want.length) {
      want = sorted(want, x => [x[1], !must.includes(x[0]), bits(req[x[0] + x[1]] & ~have, fixes), groups.indexOf(x[0])]);
      const [p, lv] = want.shift(), need = req[p + lv], todo = fixes.map((_, n) => n).filter(n => (need & ~have) >> n & 1);
      sorted(todo, n => [fixes[n].hours, n]).forEach(n => { order.push(fixes[n].id); spent += fixes[n].hours; });
      have |= need;
      if (todo.length || lv === 1) marks.push({ group: p, level: lv, at: spent, after: order.length });
    }
    extra.forEach(([n]) => { order.push(fixes[n].id); spent += fixes[n].hours; });
    const behind = sorted(groups.map((p, i) => [bits(req[p + 1] & ~core, fixes) - (hours - best[1]), i, p]).filter(b => !best[3][b[1]] && req[b[2] + 1] !== null));
    return { order, hours: spent, core: fixes.filter((_, n) => core >> n & 1).length, marks, levels: Object.fromEntries(groups.map((p, i) => [p, best[3][i]])), next: behind.length ? { group: behind[0][2], hours: behind[0][0] } : null };
  }

  // ---- exceptions.py ----------------------------------------------------------------------------
  const JOURNEY_DAYS = 30, READY_HOURS = 8, SOON = 14, DAY = 86400000;
  const causeKey = c => c.rule + "|" + c.sig;
  const day = v => { if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null; const d = new Date(v + "T00:00:00Z"); return !isNaN(d) && d.toISOString().slice(0, 10) === v ? d.getTime() : null; };
  const isoDay = t => new Date(t).toISOString().slice(0, 10);
  const wordsIn = s => String(s || "").split(/\s+/).filter(Boolean).length;
  const blocksStep = (c, findings) => c.impact === "critical" && findings.some(f => f.rule === c.rule && f.sig === c.sig && K.journey.some(j => j[0] === f.path));
  function problems(e, cause, fix, findings, today) {
    const out = [];
    if (!Object.prototype.hasOwnProperty.call(K.grounds, e.ground)) return ["Choose a ground."];
    let longest = K.grounds[e.ground][2]; const until = day(e.until), now = day(today);
    if (wordsIn(e.reason) < 5) out.push("Give the reason in a full sentence.");
    if (String(e.reason || "").length > 1000 || String(e.instead || "").length > 1000) out.push("Keep each text under 1,000 characters.");
    const step = blocksStep(cause, findings);
    if (step && wordsIn(e.instead) < 4) out.push("This barrier stops people booking. Say how they can book instead.");
    if (until === null || until <= now) out.push("Choose an end date after today.");
    else {
      if (step) longest = Math.min(longest, JOURNEY_DAYS);
      if (until > now + longest * DAY) out.push(`The longest this can run is ${longest} days, to ${isoDay(now + longest * DAY)}.`);
    }
    if (e.ground === "burden") {
      if (![e.fix_cost, e.run_cost].every(x => typeof x === "number" && x > 0 && x < 1e12)) out.push("Enter the cost of the fix and the yearly cost of running the service.");
      if (e.funded) out.push("Outside funding for accessibility rules this ground out (Art. 14(6)).");
      if (fix && !fix.ticket && fix.hours <= READY_HOURS) out.push(`${fix.id} clears this in ${g(fix.hours)} h, so it isn't a disproportionate burden.`);
    }
    if (e.ground === "old-media") {
      if (cause.rule !== "video-caption") out.push("This ground only covers recorded audio and video.");
      else { const late = Object.keys(K.videos).filter(s => cause.sig.includes(s) && K.videos[s].published >= "2025-06-28"); if (late.length) out.push(`This video was published on ${K.videos[late[0]].published}, after 28 June 2025.`); }
    }
    if (e.ground === "third-party" && !(cause.sig.includes('src="http') && !cause.sig.includes(K.domain))) out.push("This barrier is in the site's own code, not third-party content.");
    return out;
  }
  function state(e, today) {
    if (e.status !== "accepted") return e.status;
    const left = Math.round((day(e.until) - day(today)) / DAY);
    return left < 0 ? "ended" : left <= SOON ? "ending" : "active";
  }
  const inForce = (es, today) => es.filter(e => ["active", "ending"].includes(state(e, today)));

  // ---- report.py --------------------------------------------------------------------------------
  const RRANK = { "Does not support": 3, "Partially supports": 2, Supports: 1, "Not applicable": 0 };
  function rows(conf, cs, manual, issues, excepted) {
    const auto = Object.fromEntries(conf.map(c => [c.sc, c])); manual = manual || {}; excepted = new Set(excepted || []);
    return K.wcag.map(([sc, level, nm]) => {
      const a = auto[sc], m = manual[sc], notes = []; let found = a && a.status !== "Supports" ? a.status : null, checked = !!a;
      if (sc === "2.4.3" && issues) {
        checked = true; const bad = Object.keys(issues).filter(p => issues[p].length);
        if (bad.length) { found = "Partially supports"; notes.push("Focus order differs from the expected order on " + bad.join(", ")); }
      }
      cs.forEach(c => { if (c.sc === sc && found) notes.push(`${c.title} (${c.scope === "sitewide" ? "every page" : c.pages.join(", ")})` + (excepted.has(causeKey(c)) ? ", exception in force" : "")); });
      if (m && m.note) notes.push(m.note);
      const result = m && found ? (RRANK[m.result] > RRANK[found] ? m.result : found) : found || (m ? m.result : checked ? "Automated checks pass" : "Not evaluated");
      const how = (checked ? ["Automated"] : []).concat(m ? [(checked ? "tested by " : "Tested by ") + m.by] : []).join(" and ") || "Not tested";
      return { sc, level, name: nm, clause: K.new22.includes(sc) ? null : "9." + sc, result, how, remarks: notes.join("; ") };
    });
  }
  function standing(rs) {
    const failing = rs.filter(r => r.result === "Does not support" || r.result === "Partially supports").length, untested = rs.filter(r => r.result === "Automated checks pass" || r.result === "Not evaluated").length;
    return { failing, untested, status: failing ? "partially" : untested ? "untested" : "fully" };
  }
  const cell = v => { v = v == null ? "" : String(v); return /^[=+\-@\t\r]/.test(v) ? "'" + v : v; };
  const csvRow = xs => xs.map(x => '"' + String(x).replace(/"/g, '""') + '"').join(",") + "\r\n";
  const toCsv = rs => csvRow(["WCAG 2.2", "Level", "Name", "EN 301 549 V3.2.1", "Result", "How", "Remarks"]) +
    rs.map(r => csvRow([r.sc, r.level, r.name, r.clause || "Not in this version", r.result, r.how, r.remarks].map(cell))).join("");
  const h = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" }[c]));
  function toHtml(rs, doc, title, about) {
    const st = doc.map(s => `<h2>${h(s.heading)}</h2>` + s.body.map(b => `<p>${h(b)}</p>`).join("") + (s.list.length ? "<ul>" + s.list.map(x => `<li>${h(x)}</li>`).join("") + "</ul>" : "")).join("");
    const body = rs.map(r => `<tr><th scope="row">${r.sc} ${h(r.name)}</th><td>${r.level}</td><td>${r.clause || "Not in V3.2.1"}</td><td>${h(r.result)}</td><td>${h(r.how)}</td><td>${h(r.remarks)}</td></tr>`).join("");
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
      `<title>${h(title)}</title><style>body{font:16px/1.5 system-ui,sans-serif;max-width:1000px;margin:40px auto;padding:0 20px;color:#1b1c1e}` +
      "table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #c9cac6}" +
      `thead th{border-bottom:2px solid #1b1c1e}</style></head><body><main><h1>${h(title)}</h1><p>${h(about)}</p>${st}<h2>Conformance by criterion</h2><table>` +
      '<thead><tr><th scope="col">Criterion</th><th scope="col">Level</th><th scope="col">EN 301 549 V3.2.1</th><th scope="col">Result</th>' +
      `<th scope="col">How</th><th scope="col">Remarks</th></tr></thead><tbody>${body}</tbody></table></main></body></html>`;
  }
  const MONTHS = "January February March April May June July August September October November December".split(" ");
  const longDate = iso => { const [y, m, d] = iso.split("-"); return `${+d} ${MONTHS[+m - 1]} ${y}`; };
  const where = c => c.scope === "sitewide" ? "every page" : c.pages.slice(0, 3).join(", ") + (c.pages.length > 3 ? ` and ${c.pages.length - 3} more` : "");
  function statementDoc(rs, cs, exceptions, prepared) {
    const st = standing(rs), cov = Object.fromEntries((exceptions || []).map(e => [e.cause, e]));
    const line = { fully: "This website fully conforms to WCAG 2.2 level AA.",
      untested: `No failures were found, and ${st.untested} of ${rs.length} criteria haven't been tested by a person yet. Full conformance isn't claimed.`,
      partially: `This website is partially conformant with WCAG 2.2 level AA: ${st.failing} of ${rs.length} criteria aren't fully met` + (st.untested ? ` and ${st.untested} haven't been tested by a person yet.` : ".") }[st.status];
    const doc = [{ heading: "Our commitment", body: [`${K.brand} wants everyone to be able to plan and book a crossing on ${K.domain}.`], list: [] }, { heading: "Status", body: [line], list: [] }];
    const plain = uniq(cs.filter(c => !cov[causeKey(c)]).map(c => c.title + (c.rule === "color-contrast" ? " in " + c.sig.split(" ")[0] : "") + ` (${where(c)}). WCAG ${c.sc}.`));
    if (plain.length) doc.push({ heading: "What isn't accessible yet", body: [], list: plain });
    const held = cs.filter(c => cov[causeKey(c)]).map(c => {
      const e = cov[causeKey(c)], gr = K.grounds[e.ground];
      return `${c.title} (${where(c)}). ${gr[0]}` + (e.ground === "scheduled" ? "" : `, Directive (EU) 2019/882 ${gr[1]}`) + `, until ${longDate(e.until)}.` + (e.instead ? ` Instead: ${e.instead.replace(/\.+$/, "")}.` : "");
    });
    if (held.length) doc.push({ heading: "Exceptions", body: [], list: held });
    return doc.concat([{ heading: "Tell us", body: ["If something stops you, call the harbour office or use the contact form and we will help you book. If our answer doesn't help, you can contact the accessibility authority in your country."], list: [] },
      { heading: "This statement", body: [`Prepared on ${longDate(prepared)} from an audit of the site.`], list: [] }]);
  }

  // ---- fixes.py: applying a fix -------------------------------------------------------------------
  function applyFix(web, ops) {
    const out = { pages: Object.assign({}, web.pages), css: web.css };
    ops.forEach(op => {
      const a = op[op.length - 2], b = op[op.length - 1];
      if (op[0] === "css") { if (!out.css.includes(a)) throw new Error("site.css changed since the audit."); out.css = out.css.split(a).join(b); }
      else if (op[0] === "all") {
        let hit = false; Object.keys(out.pages).forEach(p => { if (out.pages[p].includes(a)) { out.pages[p] = out.pages[p].split(a).join(b); hit = true; } });
        if (!hit) throw new Error("The template changed since the audit.");
      } else { if (!out.pages[op[1]].includes(a)) throw new Error(op[1] + " changed since the audit."); out.pages[op[1]] = replaceOnce(out.pages[op[1]], a, b); }
    });
    return out;
  }
  function recolour(fx, colour) {
    const sw = fx.swatch; colour = validHex(colour);
    if (sw.bgs.some(b => contrast(colour, b) < sw.need)) throw new Error(`${colour} doesn't reach ${g(sw.need)}:1 on every background.`);
    const old = fx.ops[0][1];
    return Object.assign({}, fx, { ops: [["css", old, old.split("color:" + sw.before).join("color:" + colour)]], swatch: Object.assign({}, sw, { after: colour }) });
  }

  return { init, numbered, parse, walk, runSite, causes, score, screenReader, stops, record, orderDiff, journey, conformance, headOf, evaluate, match, plan, problems, state, inForce, blocksStep, causeKey, rows, standing, toCsv, toHtml, statementDoc, longDate, applyFix, recolour, validHex, contrast, key, ks, checkPage, parseCss };
});
