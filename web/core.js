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
  const set = s => new Set(s.split(" "));
  const VOID = set("meta link img input br hr source track area col wbr base embed param"), RAW = set("script style template noscript iframe noembed noframes xmp"), RCDATA = set("title textarea");
  const SILENT = new Set([...RAW, "option", "title"]), CELL = set("td th caption"), TABLE = set("table thead tbody tfoot tr td th caption");
  const ENDS_P = set("address article aside blockquote details dialog div dl fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hgroup hr main menu nav ol p pre section table ul");
  const MAX_DEPTH = 256;
  const CP1252 = [8364, 129, 8218, 402, 8222, 8230, 8224, 8225, 710, 8240, 352, 8249, 338, 141, 381, 143, 144, 8216, 8217, 8220, 8221, 8226, 8211, 8212, 732, 8482, 353, 8250, 339, 157, 382, 376];
  function codepoint(n) {
    if (n === 0 || n > 0x10ffff || (n >= 0xd800 && n <= 0xdfff)) return "\ufffd";
    if (n >= 0x80 && n <= 0x9f) return String.fromCodePoint(CP1252[n - 0x80]);
    if ((n < 32 && ![9, 10, 12, 13].includes(n)) || n === 127 || (n >= 0xfdd0 && n <= 0xfdef) || (n & 0xfffe) === 0xfffe) return "";
    return String.fromCodePoint(n);
  }
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const unescape = s => s.replace(/&(?:#([0-9]+)|#[xX]([0-9a-fA-F]+)|([a-zA-Z][a-zA-Z0-9]*));/g, (m, d, h, n) => d ? codepoint(+d) : h ? codepoint(parseInt(h, 16)) : n === "apos" ? "'" : has(K.entities, n) ? String.fromCodePoint(K.entities[n]) : m);
  function mk(tag, attrs, raw, parent) { return { tag, attrs, raw, parent, children: [], text: "", idx: 0 }; }
  const get = (n, k) => (k in n.attrs ? n.attrs[k] : null);
  const classes = n => (n.attrs.class || "").split(/\s+/).filter(Boolean);
  function ancestors(n) { const o = []; for (let a = n.parent; a; a = a.parent) o.push(a); return o; }
  function walk(n) { const o = []; (function go(x) { o.push(x); x.children.forEach(go); })(n); return o; }
  const allText = n => squash([n.text].concat(n.children.filter(c => !RAW.has(c.tag)).map(allText)).join(" "));
  /* The open element that the start of `tag` ends by itself (a <li> ends the last <li>). */
  function implied(cur, tag) {
    const up = (find, stop) => { for (let n = cur; n && !stop.has(n.tag); n = n.parent) if (find.has(n.tag)) return n; return null; };
    let hit = null;
    if (tag === "li") hit = up(set("li"), set("ul ol menu td th caption"));
    else if (tag === "dt" || tag === "dd") hit = up(set("dt dd"), set("dl td th caption"));
    else if (tag === "option") hit = up(set("option"), set("select datalist"));
    else if (tag === "optgroup") { hit = up(set("option optgroup"), set("select datalist")); if (hit && hit.parent.tag === "optgroup") hit = hit.parent; }
    else if (tag === "td" || tag === "th") hit = up(set("td th"), set("tr table"));
    else if (tag === "tr") hit = up(set("tr"), set("table"));
    else if (tag === "thead" || tag === "tbody" || tag === "tfoot") hit = up(set("thead tbody tfoot"), set("table")) || up(set("tr"), set("table"));
    else if (tag === "a" || tag === "button") hit = up(set(tag), CELL);
    if (!hit && ENDS_P.has(tag)) hit = up(set("p"), set("td th caption button table object svg"));
    return hit;
  }
  function parse(html) {
    const rootNode = mk("#root", Object.create(null), "", null);
    let cur = rootNode, n = 0, depth = 0, i = html[0] === "\ufeff" ? 1 : 0, foreign = null;
    const tagRe = /<([a-zA-Z][^\s/>]*)((?:[^>=]+|=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)?)*)/y, endRe = /<\/([a-zA-Z][^\s/>]*)[^>]*>/y;
    while (i < html.length) {
      const lt = html.indexOf("<", i);
      if (lt < 0) { cur.text += unescape(html.slice(i)); break; }
      if (lt > i) cur.text += unescape(html.slice(i, lt));
      i = lt;
      if (html.startsWith("<!--", i)) {
        if (html.startsWith("<!-->", i) || html.startsWith("<!--->", i)) { i = html.indexOf(">", i) + 1; continue; }
        const e = html.indexOf("-->", i + 4); i = e < 0 ? html.length : e + 3; continue;
      }
      const nxt = html[i + 1];
      if (nxt === "!" || nxt === "?" || (nxt === "/" && !/[a-zA-Z]/.test(html[i + 2] || ""))) { const e = html.indexOf(">", i); i = e < 0 ? html.length : e + 1; continue; }
      if (nxt === "/") {
        endRe.lastIndex = i;
        const m = endRe.exec(html); if (!m) { rootNode.end = i; break; }
        i = endRe.lastIndex;
        const tag = m[1].toLowerCase(); let x = cur, up = 1, leaves = false;
        while (x && x.tag !== tag) { leaves = leaves || x === foreign; if (CELL.has(x.tag) && !TABLE.has(tag)) { x = null; break; } x = x.parent; up++; }
        if (x && x.parent) { cur = x.parent; depth -= up; if (leaves || foreign === x) foreign = null; }
        continue;
      }
      tagRe.lastIndex = i;
      let m = tagRe.exec(html);
      if (!m) { cur.text += "<"; i++; continue; }
      if (html[tagRe.lastIndex] !== ">") { rootNode.end = i; break; } // the page ends inside a tag
      i = tagRe.lastIndex + 1;
      const tag = m[1].toLowerCase(), body = m[2], attrs = Object.create(null);
      for (const a of body.matchAll(/([^\s/>=][^\s/>=]*)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]*))?/g)) {
        const k = a[1].toLowerCase(), v = a[2];
        if (!(k in attrs)) attrs[k] = v == null ? null : unescape(v.length > 1 && /^["']/.test(v) && v.endsWith(v[0]) ? v.slice(1, -1) : v);
      }
      const shut = foreign ? null : implied(cur, tag);
      if (shut) { while (cur !== shut) { cur = cur.parent; depth--; } cur = cur.parent; depth--; }
      const node = mk(tag, attrs, html.slice(lt, i), cur);
      node.idx = ++n; node.at = lt;
      cur.children.push(node);
      if (!foreign && (RAW.has(tag) || RCDATA.has(tag))) {
        const re = new RegExp("</" + tag + "(?=[\\s/>])", "gi"); re.lastIndex = i; m = re.exec(html);
        const end = m ? m.index : html.length, e = html.indexOf(">", end);
        node.text = RCDATA.has(tag) ? unescape(html.slice(i, end)) : html.slice(i, end);
        node.until = i = e < 0 ? html.length : e + 1;
        continue;
      }
      const closed = VOID.has(tag) || ((foreign || tag === "svg" || tag === "math") && body.trimEnd().endsWith("/"));
      if (!closed && depth < MAX_DEPTH) { cur = node; depth++; if (!foreign && (tag === "svg" || tag === "math")) foreign = node; }
    }
    return rootNode;
  }

  /* The page with each element's number on it, for the frame. Event handlers become inert data, and
     nothing on the page may load another page into the frame. */
  function numbered(html) {
    let out = "", at = 0;
    walk(parse(html)).slice(1).forEach(n => {
      const end = n.at + n.raw.length;
      out += html.slice(at, n.at) + (n.tag === "base" || (n.tag === "meta" && get(n, "http-equiv") !== null) ? "" : n.raw.replace(/^<([^\s/>]+)/, `<$1 data-n="${n.idx}"`).replace(/([\s/"'])on(\w+)(?=\s*=)/gi, "$1data-on$2"));
      at = end;
    });
    return out + html.slice(at);
  }

  const UA_SIZE = Object.assign(Object.create(null), { h1: 2, h2: 1.5, h3: 1.17, h5: 0.83, h6: 0.67, small: 0.8333 });
  const UA_BOLD = new Set("h1 h2 h3 h4 h5 h6 b strong th".split(" "));
  const SIZE_WORDS = Object.assign(Object.create(null), { "xx-small": 9, "x-small": 10, small: 13, medium: 16, large: 18, "x-large": 24, "xx-large": 32 });
  const UNSET = new Set(["inherit", "initial", "unset", "revert", "currentcolor", ""]), CLEAR = new Set(["transparent", "none"]);
  const clean = css => css.replace(/\/\*[\s\S]*?(?:\*\/|$)/g, m => " ".repeat(m.length));
  const selectors = pre => pre.split(",").map(s => squash(s.replace(/>/g, " > ")));
  function own(body) { while (body.includes("{")) { const cut = body.replace(/[^;{}]*\{[^{}]*\}?/g, ""); if (cut === body) break; body = cut; } return body; }
  function blocks(css) {
    const out = []; let depth = 0, start = 0, first = 0, pre = "";
    for (const m of css.matchAll(/"(?:[^"\\\n]|\\[\s\S])*"|'(?:[^'\\\n]|\\[\s\S])*'|[{};]/g)) {
      const ch = m[0], i = m.index;
      if (ch === "{") { if (depth === 0) { pre = css.slice(start, i); first = start; start = i + 1; } depth++; }
      else if (ch === "}" && depth) { depth--; if (depth === 0) { out.push([pre.trim(), css.slice(start, i), first + pre.length - pre.trimStart().length, i + 1]); start = i + 1; } }
      else if (ch === ";" && depth === 0) start = i + 1;
    }
    return out;
  }
  /* The source text of the last block for this selector that sets `prop`. */
  function locate(css, sel, prop) {
    let found = null; const re = new RegExp("(?<![\\w-])" + prop + "\\s*:", "i");
    blocks(clean(css)).forEach(([pre, body, a, b]) => { if (!pre.startsWith("@") && selectors(pre).includes(sel) && re.test(own(body))) found = css.slice(a, b); });
    return found;
  }
  /* Adds one declaration. A shorthand also sets the longhands the rules look at. */
  function declare(props, decl) {
    const c = decl.indexOf(":"); let k = decl.slice(0, c).trim().toLowerCase(); const v = decl.slice(c + 1).trim();
    if (k === "background-color") k = "background";
    else if (k === "background") props["background-image"] = "none";
    else if (k === "font") {
      const size = /(?:^|\s)(\d*\.?\d+(?:px|rem|em|%|pt)|(?:xx?-)?(?:small|large)|medium)(?=[\s/]|$)/i.exec(v);
      if (size) {
        const heavy = /(?:^|\s)(bold|bolder|[1-9]00)\s/i.exec(v.slice(0, size.index + size[0].length - size[1].length) + " ");
        props["font-size"] = size[1]; props["font-weight"] = heavy ? heavy[1] : "normal";
      }
    }
    props[k] = v;
  }
  function parseCss(css) {
    const rules = [], names = {};
    blocks(clean(css)).forEach(([sel, body]) => {
      if (sel.startsWith("@")) return;
      const normal = {}, strong = {};
      own(body).split(";").forEach(decl => {
        if (!decl.includes(":")) return;
        const m = /\s*!\s*important\s*$/i.exec(decl);
        declare(m ? strong : normal, m ? decl.slice(0, m.index) : decl);
      });
      selectors(sel).forEach(s => {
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
  /* The rules that apply to one page: the stylesheet and then the page's own <style> elements. */
  function sheet(rootNode, css, shared) {
    const mine = walk(rootNode).filter(n => n.tag === "style" && ["all", "screen", ""].includes((get(n, "media") || "all").trim().toLowerCase())).map(n => n.text);
    return mine.length ? parseCss([css].concat(mine).join("\n")) : shared || parseCss(css);
  }
  const SIMPLE = /^([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)$/;
  function attrTest(n, test) {
    const m = /^\s*([\w-]+)\s*(?:([~|^$*]?=)\s*(?:"([^"]*)"|'([^']*)'|([\w-]+))\s*)?$/.exec(test), k = m && m[1].toLowerCase();
    if (!m || !(k in n.attrs)) return false;
    if (!m[2]) return true;
    const have = n.attrs[k] || "", want = [m[3], m[4], m[5]].find(x => x !== undefined), op = m[2];
    if (op === "=") return have === want;
    if (op === "|=") return have === want || have.startsWith(want + "-");
    if (op === "~=") return have.split(/\s+/).filter(Boolean).includes(want);
    return !!want && (op === "^=" ? have.startsWith(want) : op === "$=" ? have.endsWith(want) : have.includes(want));
  }
  function matches(n, simple) {
    const m = SIMPLE.exec(simple);
    if (!m || !simple) return false;
    if (m[1] && m[1] !== "*" && n.tag !== m[1].toLowerCase()) return false;
    for (const p of (m[2] || "").matchAll(/([.#])([\w-]+)|\[([^\]]*)\]/g)) {
      const ok = p[1] === "." ? classes(n).includes(p[2]) : p[1] === "#" ? n.attrs.id === p[2] : attrTest(n, p[3]);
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
  const specificity = t => { const s = t.replace(/\[[^\]]*\]/g, "["); return [count(s, /#[\w-]+/g), count(s, /\.[\w-]+|\[/g), count(s, /(?:^|[\s>])[a-zA-Z]/g)]; };
  /* Rules filed by the last part of their selector, so an element is only tested against rules that can match it. */
  const FILED = new WeakMap();
  function near(n, rules) {
    let f = FILED.get(rules);
    if (!f) {
      FILED.set(rules, f = new Map());
      rules.forEach((r, i) => {
        const m = r.sel.includes(":") ? null : SIMPLE.exec(r.sel.split(/\s+/).filter(Boolean).pop() || "");
        if (!m) return;
        const names = [...(m[2] || "").matchAll(/([.#])([\w-]+)|\[([^\]]*)\]/g)].filter(p => p[1]).map(p => p[1] + p[2]);
        const k = names.find(x => x[0] === "#") || names[0] || (m[1] || "*").toLowerCase();
        if (!f.has(k)) f.set(k, []);
        f.get(k).push([r, i]);
      });
    }
    return [...new Set(["*", n.tag, "#" + (n.attrs.id || ""), ...classes(n).map(c => "." + c)])].flatMap(k => f.get(k) || []);
  }
  function ownStyle(n, rules) {
    if (n._st && n._rules === rules) return n._st;
    const hits = near(n, rules).filter(h => selectorMatches(n, h[0].sel)).map(h => ({ r: h[0], k: [specificity(h[0].sel), h[1]] }));
    const out = {};
    const put = h => Object.keys(h.r.props).forEach(k => { out[k] = [h.r.props[k], h.r.sel]; });
    sorted(hits.filter(h => !h.r.important), h => h.k).forEach(put);
    const inline = {};
    (get(n, "style") || "").split(";").forEach(d => { if (d.includes(":")) declare(inline, d.replace(/\s*!\s*important\s*$/i, "")); });
    Object.keys(inline).forEach(k => { out[k] = [inline[k], "style attribute"]; });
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
    const val = (st, k) => (k in st ? st[k][0].trim().toLowerCase() : null);
    let color = ["#000000", "browser default"], background = ["#ffffff", "browser default"];
    for (let i = 0; i < chain.length; i++) {
      const v = val(styles[i], "color"), tag = chain[i].tag;
      if (v !== null && !UNSET.has(v)) { color = [parseColour(v), styles[i].color[1]]; break; }
      if (v === null && has(UA_COLOR, tag) && (tag !== "a" || get(chain[i], "href") !== null)) { color = [UA_COLOR[tag], "browser default"]; break; }
    }
    for (let i = 0; i < chain.length; i++) {
      const v = val(styles[i], "background"), im = val(styles[i], "background-image"), tag = chain[i].tag;
      if (im !== null && !CLEAR.has(im) && !UNSET.has(im)) { background = [null, styles[i]["background-image"][1]]; break; }
      if (v !== null && !UNSET.has(v) && !CLEAR.has(v)) { background = [parseColour(v), styles[i].background[1]]; break; }
      if (v === null && has(UA_BACK, tag)) { background = [UA_BACK[tag], "browser default"]; break; }
    }
    if (styles.some(st => "opacity" in st && !["1", "1.0", "100%"].includes(st.opacity[0].trim()))) color = [null, color[1]];
    return { color, background, size, weight };
  }
  const UA_COLOR = { a: "#0000ee", button: "#000000", input: "#000000", select: "#000000", textarea: "#000000" }, UA_BACK = { button: "#efefef", input: "#ffffff", select: "#ffffff", textarea: "#ffffff" };
  const styled = (st, k) => (k in st ? st[k][0].trim().toLowerCase() : "");
  function rendered(n, rules) {
    let seen = null;
    for (let x = n; x; x = x.parent) {
      const st = ownStyle(x, rules), vis = styled(st, "visibility");
      if ("hidden" in x.attrs || styled(st, "display") === "none") return false;
      if (seen === null && ["visible", "hidden", "collapse"].includes(vis)) seen = vis;
    }
    return seen === null || seen === "visible";
  }
  function length(value) {
    const m = /^(\d+(?:\.\d+)?|\.\d+)(px|rem|em|pt)?$/.exec((value || "").trim().toLowerCase());
    return !m || (!m[2] && parseFloat(m[1])) ? null : parseFloat(m[1]) * { px: 1, rem: 16, em: 16, pt: 4 / 3, "": 1 }[m[2] || ""];
  }
  const visuallyHidden = (n, rules) => [n].concat(ancestors(n)).some(x => {
    if (classes(x).some(c => c === "sr-only" || c === "visually-hidden" || c === "screen-reader-text")) return true;
    const st = ownStyle(x, rules);
    return ["absolute", "fixed"].includes(styled(st, "position")) && ("clip" in st || "clip-path" in st || length(styled(st, "width")) === 1);
  });
  const SHOWS = ["box-shadow", "border", "border-color", "border-bottom", "background", "text-decoration"];
  /* true: the outline goes away; false: something shows; null: neither. */
  function ring(p, shows) {
    if (shows.some(k => k in p && !["none", "0", "transparent", ""].includes(p[k].trim().toLowerCase()))) return false;
    if ("outline" in p) return /^(?:none|0(?:px)?)(?:\s[\s\S]*)?$/.test(p.outline.trim().toLowerCase());
    return (p["outline-style"] || "").trim().toLowerCase() === "none" || (p["outline-width"] && length(p["outline-width"]) === 0) ? true : null;
  }
  function lostFocus(rootNode, rules) {
    const offs = [], shows = [];
    rules.forEach(r => {
      const base = r.sel.replace(/:focus(?:-visible)?$/, ""), on = base !== r.sel; if (base.includes(":")) return;
      const now = on ? ring(r.props, SHOWS) : ring(r.props, []) ? true : null;
      if (now !== null) (now ? offs : shows).push([r.sel, base && !/[ >]$/.test(base) ? base : base + "*"]);
    });
    if (!offs.length) return [];
    const stopsHere = walk(rootNode).filter(focusable), kept = new Set(stopsHere.filter(n => shows.some(s => selectorMatches(n, s[1]))).map(n => n.idx));
    return offs.map(([sel, base]) => [sel, stopsHere.filter(n => !kept.has(n.idx) && selectorMatches(n, base))]).filter(x => x[1].length);
  }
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
  const kind = n => (get(n, "type") || "").trim().toLowerCase();
  function inactive(n) {
    if (!NATIVE.has(n.tag)) return false;
    let legend = false;
    for (let a = n; a; a = a.parent) { if ("disabled" in a.attrs && (a === n || (a.tag === "fieldset" && !legend))) return true; legend = a.tag === "legend"; }
    return false;
  }
  function focusable(n) {
    const ti = tabindex(n);
    if ((ti !== null && ti < 0) || inactive(n) || [n].concat(ancestors(n)).some(a => "inert" in a.attrs)) return false;
    if (ti !== null) return true;
    if (n.tag === "a" || n.tag === "area") return get(n, "href") !== null;
    if (n.tag === "summary") return n.parent.tag === "details";
    if ("contenteditable" in n.attrs) return (get(n, "contenteditable") || "true").toLowerCase() !== "false";
    return NATIVE.has(n.tag) && kind(n) !== "hidden";
  }
  function name(n, rootNode) {
    const label = (get(n, "aria-label") || "").trim(); if (label) return label;
    const by = get(n, "aria-labelledby");
    if (by) {
      const refs = {}; walk(rootNode).forEach(x => { const id = get(x, "id"); if (id && by.split(/\s+/).includes(id)) refs[id] = allText(x); });
      const t = by.split(/\s+/).map(i => refs[i]).filter(Boolean).join(" "); if (t) return t;
    }
    if (n.tag === "img" || (n.tag === "input" && kind(n) === "image")) return (get(n, "alt") || get(n, "title") || "").trim();
    if (n.tag === "input" && ["submit", "reset", "button"].includes(kind(n))) return (get(n, "value") || { submit: "Submit", reset: "Reset" }[kind(n)] || get(n, "title") || "").trim();
    if (n.tag === "input" || n.tag === "select" || n.tag === "textarea") {
      const id = get(n, "id"), lab = id && walk(rootNode).find(x => x.tag === "label" && get(x, "for") === id), wrap = ancestors(n).find(a => a.tag === "label");
      return (lab ? allText(lab) : "") || (wrap ? allText(wrap) : "") || (get(n, "title") || "").trim();
    }
    const parts = [n.text];
    n.children.forEach(function inside(c) {
      if (RAW.has(c.tag) || get(c, "aria-hidden") === "true") return;
      parts.push(c.tag === "img" && !get(c, "aria-label") ? get(c, "alt") || "" : get(c, "aria-label") || c.text);
      c.children.forEach(inside);
    });
    return squash(parts.join(" ")) || (get(n, "title") || "").trim();
  }
  /* [width, height, selector] of a link or button as far as the stylesheet fixes them, padding included. */
  function target(n, rules) {
    const st = ownStyle(n, rules), val = k => styled(st, k);
    if (n.tag === "a" && ["", "inline"].includes(val("display")) && ["", "none"].includes(val("float")) && !["absolute", "fixed"].includes(val("position"))
      && !["flex", "inline-flex", "grid", "inline-grid"].includes(styled(ownStyle(n.parent, rules), "display"))) return [null, null, null];
    let pad = val("padding").split(/\s+/).filter(Boolean).map(length); if (!pad.length) pad = [0];
    const [top, right, bottom, left] = pad.length === 1 ? [pad[0], pad[0], pad[0], pad[0]] : pad.length === 2 ? [pad[0], pad[1], pad[0], pad[1]] : pad.length === 3 ? [pad[0], pad[1], pad[2], pad[1]] : pad;
    const side = { top, right, bottom, left };
    Object.keys(side).forEach(k => { if ("padding-" + k in st) side[k] = length(val("padding-" + k)); });
    const size = (k, a, b) => {
      const v = [k, "min-" + k].filter(x => x in st).map(x => length(val(x))).filter(x => x !== null);
      if (!v.length || side[a] === null || side[b] === null) return null;
      const around = side[a] + side[b];
      return val("box-sizing") === "border-box" || n.tag === "button" ? Math.max(...v, around) : Math.max(...v) + around;
    };
    const src = ["width", "min-width", "height", "min-height"].find(k => k in st);
    return [size("width", "left", "right"), size("height", "top", "bottom"), src ? st[src][1] : null];
  }
  const zoomOff = content => content.toLowerCase().split(/[,;]/).some(part => {
    const c = part.indexOf("="), k = (c < 0 ? part : part.slice(0, c)).trim(), v = c < 0 ? "" : part.slice(c + 1).trim();
    return (k === "user-scalable" && (v === "no" || v === "0")) || (k === "maximum-scale" && /^(\d+(\.\d*)?|\.\d+)$/.test(v) && parseFloat(v) < 2);
  });
  const clip = (s, n) => Array.from(s).slice(0, n).join("");
  function checkPage(path, html, css, shared) {
    const rootNode = parse(html), rules = sheet(rootNode, css, shared), all = walk(rootNode), out = [];
    rootNode._css = rules;
    const add = (rule, node, sig, evidence, extra) => {
      const [sc, level, impact, , , people] = K.rules[rule];
      out.push(Object.assign({ rule, path, sc, level, impact, people, sig, evidence, node: node ? node.idx : 0, snippet: node ? node.raw : sig }, extra));
    };
    const htmlEl = all.find(n => n.tag === "html");
    if (htmlEl && !(get(htmlEl, "lang") || "").trim()) add("html-lang", htmlEl, htmlEl.raw, "<html> has no lang attribute");
    else if (!htmlEl) add("html-lang", null, "<html> missing", "no <html lang> in the page", { snippet: "<html>" });
    const title = all.find(n => n.tag === "title" && !ancestors(n).some(a => a.tag === "svg"));
    if (!title || !allText(title)) add("document-title", htmlEl, "<title> missing", "no <title> in <head>", { snippet: "<title>" });
    all.filter(n => n.tag === "meta" && (get(n, "name") || "").trim().toLowerCase() === "viewport").forEach(m => {
      if (zoomOff(get(m, "content") || "")) add("meta-viewport", m, m.raw, `viewport content="${get(m, "content")}"`);
    });
    let last = 0;
    all.forEach(n => {
      if ((n.tag === "#root" && !n.text.trim()) || !rendered(n, rules)) return;
      const chain = [n].concat(ancestors(n)), silent = chain.some(a => get(a, "aria-hidden") === "true"), plain = ["presentation", "none"].includes((get(n, "role") || "").trim().toLowerCase());
      if (!silent && /^h[1-6]$/.test(n.tag)) {
        const lvl = +n.tag[1];
        if (last && lvl > last + 1) add("heading-order", n, n.raw + allText(n), `<${n.tag}> "${allText(n)}" follows an <h${last}>`);
        last = lvl;
      }
      if (n.tag === "img" && !silent && !plain) {
        const alt = "alt" in n.attrs ? get(n, "alt") || "" : null;
        if (alt === null) { if (!name(n, rootNode)) add("image-alt", n, n.raw, `${get(n, "src") || "an image"} has no alt attribute`); }
        else if (/\.(jpe?g|png|gif|svg|webp|avif)$|^(img|dsc|image)[_-]?\d+/i.test(alt.trim())) add("image-alt", n, n.raw, `alt is the file name "${alt}"`);
        else if (/^(image|picture|photo) of\b/i.test(alt.trim())) add("image-alt", n, n.raw, `alt starts with "${alt.trim().split(/\s+/)[0]} of", which the screen reader already says`);
      }
      if (n.tag === "a" && get(n, "href") !== null && !silent) {
        const nm = name(n, rootNode);
        if (!nm) add("link-name", n, get(n, "class") ? n.raw.replace(/href="[^"]*"/g, 'href="…"') : n.raw, `link to ${get(n, "href")} has no text, alt or aria-label`);
        else if (GENERIC.has(nm.toLowerCase().replace(/^[ .]+|[ .]+$/g, ""))) add("link-purpose", n, `link text "${nm}"`, `link text "${nm}" (goes to ${get(n, "href")})`);
      }
      if (n.tag === "button" && !silent && !name(n, rootNode)) add("button-name", n, n.raw, "icon-only button with no text, aria-label or title");
      if (["input", "select", "textarea"].includes(n.tag) && !silent && !["hidden", "submit", "reset", "button"].includes(kind(n)) && !name(n, rootNode)) {
        const ph = get(n, "placeholder");
        add("label", n, n.raw.replace(/(name|placeholder)="[^"]*"/g, '$1="…"'), (kind(n) === "image" ? "no alt on an image button" : "no <label>, aria-label or title") + (ph ? `; only a placeholder "${ph}"` : ""));
      }
      if (get(n, "onclick") !== null && !NATIVE.has(n.tag) && !DELEGATES.has(n.tag) && tabindex(n) === null && !focusable(n)) {
        add("keyboard", n, n.raw, `<${n.tag}> with onclick="${get(n, "onclick")}" has no tabindex, role or key handler`);
      }
      if (n.tag === "button" || n.tag === "a") {
        const [w, h, src] = target(n, rules);
        if ((w !== null && w < 24) || (h !== null && h < 24)) {
          add("target-size", n, src, `${w === null ? "auto" : g(w)} × ${h === null ? "auto" : g(h)} px target (needs at least 24 × 24)`, { css: src });
        }
      }
      if (n.tag === "table" && !plain && !walk(n).some(c => c.tag === "th")) add("table-headers", n, n.raw, "no <th> cells; the first row is styled as headers but marked up as data");
      if (n.tag === "video" && !walk(n).some(c => c.tag === "track" && ["captions", "subtitles"].includes(get(c, "kind")))) add("video-caption", n, n.raw, `${get(n, "src") || (n.children.filter(c => c.tag === "source").map(c => get(c, "src")).find(Boolean)) || "a video"} has no <track kind="captions">`);
      if (get(n, "aria-hidden") === "true" && !ancestors(n).some(a => get(a, "aria-hidden") === "true")) walk(n).filter(c => focusable(c) && rendered(c, rules)).forEach(c => add("aria-hidden-focus", c, c.raw, `${c.raw} sits inside aria-hidden="true" but can still take focus`));
      if (n.text.trim() && !SILENT.has(n.tag) && !chain.some(a => a.tag === "svg" || inactive(a)) && !visuallyHidden(n, rules)) {
        const cs = computed(n, rules), fg = cs.color[0], bg = cs.background[0], need = largeText(cs.size, cs.weight) ? 3 : 4.5;
        const ratio = fg && bg ? contrast(fg, bg) : null;
        if (ratio !== null && ratio < need) {
          add("color-contrast", n, `${cs.color[1]} {color:${fg}}`, `${ratio.toFixed(2)}:1 for "${clip(n.text.trim(), 40)}" (${g(cs.size)}px), needs ${g(need)}:1`,
            { fg, bg, ratio: +ratio.toFixed(2), need, css: cs.color[1] });
        }
      }
    });
    lostFocus(rootNode, rules).forEach(([sel, hits]) => add("focus-visible", hits[0], `${sel}{outline:none}`, `${sel} {outline:none} applies to ${hits.length} element(s) here`, { css: sel }));
    return [out, rootNode];
  }

  // ---- audit.py ---------------------------------------------------------------------------------
  const IMPACT_W = { critical: 8, serious: 5, moderate: 2, minor: 1 };
  const key = f => [f.rule, f.path, f.css || f.snippet];
  const ks = f => key(f).join("\u0001");
  function runSite(web) {
    const rules = parseCss(web.css), findings = [], roots = {};
    Object.keys(web.pages).forEach(p => { const [fs, r] = checkPage(p, web.pages[p], web.css, rules); fs.forEach(f => findings.push(f)); roots[p] = r; });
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
  const LANDMARK = Object.assign(Object.create(null), { header: "banner", nav: "navigation", main: "main", footer: "content information" });
  function screenReader(rootNode, findings) {
    const flagged = {}, lines = [];
    findings.forEach(f => (flagged[f.node] = flagged[f.node] || []).push(f.rule));
    (function visit(n) {
      if (RAW.has(n.tag) || n.tag === "head" || n.tag === "svg" || "hidden" in n.attrs || get(n, "aria-hidden") === "true") return;
      let say = null, kind = "text", nm;
      if (n.tag in LANDMARK) { say = LANDMARK[n.tag] + " landmark"; kind = "landmark"; }
      else if (/^h[1-6]$/.test(n.tag)) { say = `heading level ${n.tag[1]}, ${allText(n)}`; kind = "heading"; }
      else if (n.tag === "a" && get(n, "href") !== null) { nm = name(n, rootNode); say = nm ? "link, " + nm : "link"; kind = "link"; }
      else if (n.tag === "button") { nm = name(n, rootNode); say = nm ? nm + ", button" : "button"; kind = "control"; }
      else if (n.tag === "img") { const alt = "alt" in n.attrs ? get(n, "alt") || "" : null; if (alt === "") return; say = "image, " + (alt !== null ? alt : (get(n, "src") || "no description").split("/").pop()); kind = "image"; }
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
  const invisible = (rootNode, rules) => new Set([].concat(...lostFocus(rootNode, rules).map(x => x[1].map(n => n.idx))));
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
  const COLOR = /(?<![\w-])color\s*:\s*[^;}!]*[^;}!\s]/gi;
  /* [file, source] of the stylesheet block that decides `prop` for a selector: the site's or the page's own. */
  function block(web, path, sel, prop) {
    const mine = walk(parse(web.pages[path])).filter(n => n.tag === "style").map(n => n.text).join("\n");
    for (const [file, css] of [[path, mine], ["css", web.css]]) { const b = locate(css, sel, prop); if (b) return [file, b]; }
    return [null, null];
  }
  function suggestion(item, f, web) {
    const { rule } = item, { snippet, path } = f, edit = (file, before, after, text) => ({ file, before, after, text });
    const into = attr => snippet.replace(/^<[^\s/>]+/, m => m + " " + attr);
    if (rule === "color-contrast" && f.css) {
      const to = nearestPassing(f.fg, f.bg, f.need); if (!to) return null;
      const [file, b] = f.css === "style attribute" ? [path, snippet] : block(web, path, f.css, "color");
      if (!b || b.search(COLOR) < 0) return null;
      return edit(file, b, b.replace(COLOR, () => "color:" + to), `Use ${to}, the closest colour that reaches ${g(f.need)}:1`);
    }
    if (rule === "keyboard") {
      const m = new RegExp(esc(snippet) + "([^<]*)</(div|span|a|p)>").exec(web.pages[path]);
      return m && edit(path, m[0], snippet.replace(/^<\w+\s*/, '<button type="button" ').trimEnd() + m[1] + "</button>", "Make it a button");
    }
    if (rule === "focus-visible") {
      const [file, b] = block(web, path, f.css, "outline(?:-style|-width)?");
      return b && edit(file, b, b.replace(/(?<![\w-])outline(?:-style|-width)?\s*:[^;}]*;?\s*/gi, ""), "Give the focus ring back");
    }
    if (rule === "target-size") {
      const [file, b] = block(web, path, f.css, "(?:min-)?(?:width|height)");
      return b && edit(file, b, b.replace(/[;\s]*\}$/, ";min-width:24px;min-height:24px}"), "Make it at least 24 by 24 px");
    }
    if (rule === "meta-viewport") return edit(path, snippet, snippet.replace(/\s*[,;]?\s*(?:maximum-scale|user-scalable)\s*=\s*[\w.]+/gi, "").replace(/(content\s*=\s*["']?)\s*[,;]\s*/gi, "$1"), "Let people zoom");
    if (rule === "label") {
      const m = /placeholder="([^"]*[^"\s][^"]*)"/i.exec(snippet);
      return m && edit(path, snippet, into(`aria-label="${m[1]}"`), "Use the placeholder as its name too");
    }
    if (rule === "image-alt") {
      const m = /\salt="\s*(?:image|picture|photo) of\s+([^"]+)"/i.exec(snippet);
      return m && edit(path, snippet, snippet.slice(0, m.index) + ` alt="${m[1][0].toUpperCase() + m[1].slice(1)}"` + snippet.slice(m.index + m[0].length), "Say what it shows, not that it is an image");
    }
    if (rule === "document-title") {
      const all = walk(parse(web.pages[path])), h1 = all.find(n => n.tag === "h1"), hd = all.find(n => n.tag === "head"), nm = h1 ? allText(h1) : "";
      if (!nm || !hd || walk(hd).some(n => n.tag === "title")) return null;
      return edit(path, hd.raw, `${hd.raw}<title>${nm.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</title>`, "Use the main heading as the title");
    }
    return null;
  }
  function focusSuggestion(path, change, rootNode) {
    const n = walk(rootNode).find(x => x.idx === change.node);
    if (!n || (tabindex(n) || 0) <= 0) return null;
    return { file: path, before: n.raw, after: n.raw.replace(/\s+tabindex\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/g, ""), text: "Remove tabindex, so it follows the page" };
  }
  function afterFix(fix, web, before, max) {
    let patched; try { patched = headOf(web, [fix]); } catch (e) { return null; }
    const fs = runSite(patched)[0], m = match(before, fs);
    return !m[0].length && !m[1].length && fs.length <= max ? [patched, fs] : null;
  }
  const proved = (fix, web, before, max) => afterFix(fix, web, before, max) !== null;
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

  // ---- check.py ---------------------------------------------------------------------------------
  const OWN = "/your-page", MAX_CHARS = 400000, MAX_ELEMENTS = 5000;
  function ownPage(html, css) {
    if (!html.trim()) throw new Error("Paste the page's HTML first.");
    if (html.length + css.length > MAX_CHARS) throw new Error("Up to 400,000 characters at a time.");
    if (walk(parse(html)).length - 1 > MAX_ELEMENTS) throw new Error("Up to 5,000 elements at a time.");
    return { pages: { [OWN]: html }, css };
  }
  /* How many audits the fixed copy may use: fewer for a heavier page. */
  function budget(web) {
    let work = Array.from(web.pages[OWN]).length + Math.floor(Array.from(web.css).length / 8); const stack = [[parse(web.pages[OWN]), 0]];
    while (stack.length) { const [n, d] = stack.pop(); work += 40 + d; n.children.forEach(c => stack.push([c, d + 1])); }
    return Math.max(3, Math.min(80, Math.floor(1500000 / work)));
  }
  const groupsOf = findings => Object.fromEntries(Object.keys(K.people).map(p => {
    const hits = findings.filter(f => f.people.includes(p)).map(f => f.impact);
    return [p, hits.length ? LEVEL[hits.reduce((a, b) => RANK[b] > RANK[a] ? b : a)] : "ok"];
  }));
  function offer(f, web, findings) { const fix = suggestion(f, f, web); return fix && proved(fix, web, findings, findings.length - 1) ? fix : null; }
  function fixedCopy(web) {
    let findings = runSite(web)[0], audits = 0, i = 0; const most = budget(web), changes = [], tried = new Set();
    while (i < findings.length && audits < most) {
      const f = findings[i], k = [f.rule, f.sig, f.snippet, f.bg || ""].join("\u0001"), fix = tried.has(k) ? null : suggestion(f, f, web); let got = null;
      if (!tried.has(k) && (fix || f.css)) audits++;
      if (fix) { got = afterFix(fix, web, findings, findings.length - 1); }
      if (got) { [web, findings] = got; changes.push({ rule: f.rule, text: fix.text, file: fix.file, before: fix.before, after: fix.after }); i = 0; }
      else { tried.add(k); i++; }
    }
    return { html: web.pages[OWN], css: web.css, changes, left: findings.length, score: score(findings), people: groupsOf(findings) };
  }
  /* A page from outside, for the sandboxed frame: numbered, and without anything that runs, loads or navigates. */
  function framed(html, css, extra, script) {
    const root = parse(html), all = walk(root).slice(1), gone = new Set(["script", "noscript", "template", "link", "base", "iframe", "object", "embed", "frame", "frameset"]);
    // the content security policy blocks loading anyway; this keeps the browser from trying
    const quiet = t => t.replace(/@import[^;]*;?/gi, "").replace(/url\(\s*(?!["']?data:)[^)]*\)/gi, "none");
    const blank = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 32"><path d="M0 0h48v32H0z" fill="#e8e6df"/><path d="m15 23 6-8 4 5 3-3 5 6z" fill="#b9b4a5"/><circle cx="30" cy="11" r="2" fill="#b9b4a5"/></svg>');
    let out = "", at = 0;
    all.forEach(n => {
      out += html.slice(at, n.at).replace(/<!--[\s\S]*?(?:-->|$)/g, ""); at = n.at + n.raw.length;
      const until = RAW.has(n.tag) || RCDATA.has(n.tag) ? n.until : at;
      if (gone.has(n.tag) || (n.tag === "meta" && get(n, "http-equiv") !== null)) { at = until; return; }
      out += quiet(n.raw).replace(/^<([^\s/>]+)/, `<$1 data-n="${n.idx}"`).replace(/([\s/"'])on(\w+)(?=\s*=)/gi, "$1data-on$2").replace(/([\s/"'])(src|srcset|poster|background|data|ping|action|formaction)(?=\s*=)/gi, "$1data-x$2").replace(/^<img\b/i, m => m + ` src="${blank}"`);
      if (until > at) { out += n.tag === "style" ? quiet(html.slice(at, until)) : html.slice(at, until); if (!new RegExp("</" + n.tag + "[^<]*>$", "i").test(html.slice(at, until))) out += `</${n.tag}>`; at = until; }
    });
    out += html.slice(at, root.end).replace(/<!--[\s\S]*?(?:-->|$)/g, "");
    const style = t => "<style>" + t.replace(/<\/style/gi, "<\\/style") + "</style>";
    return "<!doctype html>" + style("img{background:#e8e6df;min-width:24px;min-height:24px;object-fit:cover}" + quiet(css)) + out + style(extra) + "<script>" + script + "</" + "script>";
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
      const a = auto[sc], notes = []; let m = manual[sc], old = null;
      if (m && m.stale) { old = m.stale.why; if (m.result === "Supports" || m.result === "Not applicable") m = null; } // a pass has to be earned again; a failure stands
      let found = a && a.status !== "Supports" ? a.status : null, checked = !!a;
      if (sc === "2.4.3" && issues) {
        checked = true; const bad = Object.keys(issues).filter(p => issues[p].length);
        if (bad.length) { found = "Partially supports"; notes.push("Focus order differs from the expected order on " + bad.join(", ")); }
      }
      cs.forEach(c => { if (c.sc === sc && found) notes.push(`${c.title} (${c.scope === "sitewide" ? "every page" : c.pages.join(", ")})` + (excepted.has(causeKey(c)) ? ", exception in force" : "")); });
      if (m && m.note) notes.push(m.note);
      if (old) notes.push("Test out of date. " + old);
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

  return { init, table: k => K[k], get, focusable, allText, squash, sorted, RAW, cmp, rank: RANK, numbered, parse, walk, runSite, causes, score, screenReader, stops, record, orderDiff, journey, conformance, headOf, evaluate, match, plan, problems, state, inForce, blocksStep, causeKey, rows, standing, toCsv, toHtml, statementDoc, longDate, applyFix, recolour, validHex, contrast, key, ks, checkPage, parseCss, OWN, ownPage, groupsOf, offer, fixedCopy, framed };
});
