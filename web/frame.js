/* Runs inside the sandboxed frame that shows an audited page: draws the marks the app sends and
   reports clicks back. The frame has no access to the app. */
(function () {
  var layer = document.createElement("div"); layer.id = "cc-layer"; document.body.appendChild(layer);
  var marks = [], path = false;
  function find(n) { return document.querySelector('[data-n="' + Number(n) + '"]'); }
  function draw() {
    layer.textContent = "";
    var pts = [];
    marks.forEach(function (m) {
      var el = find(m.n); if (!el) return;
      var r = el.getBoundingClientRect(); if (!r.width && !r.height) return;
      var x = r.left + scrollX, y = r.top + scrollY;
      if (m.stop) pts.push([x, y]);
      var box = document.createElement("div"); box.className = "cc-m " + m.cls; box.dataset.n = m.n;
      box.style.cssText = "left:" + (x - 3) + "px;top:" + (y - 3) + "px;width:" + (r.width + 6) + "px;height:" + (r.height + 6) + "px";
      layer.appendChild(box);
      if (m.label != null) {
        var b = document.createElement("button"); b.className = "cc-b " + m.cls; b.textContent = m.label; b.tabIndex = -1;
        b.style.cssText = "left:" + Math.max(10, x) + "px;top:" + Math.max(10, y) + "px";
        b.addEventListener("click", function (e) { e.preventDefault(); parent.postMessage({ cc: "pick", n: m.n }, "*"); });
        layer.appendChild(b);
      }
    });
    if (path && pts.length > 1) {
      var ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), line = document.createElementNS(ns, "polyline");
      svg.setAttribute("width", document.documentElement.scrollWidth); svg.setAttribute("height", document.documentElement.scrollHeight);
      line.setAttribute("points", pts.map(function (p) { return p.join(","); }).join(" ")); svg.appendChild(line); layer.insertBefore(svg, layer.firstChild);
    }
  }
  addEventListener("message", function (e) {
    if (e.source !== parent) return;
    var d = e.data || {};
    if (d.cc === "marks") { marks = d.marks; path = d.path; draw(); }
    if (d.cc === "hot") {
      Array.prototype.forEach.call(layer.querySelectorAll(".cc-m"), function (m) { m.classList.toggle("hot", m.dataset.n == d.n && find(d.n) !== document.documentElement); });
      var el = find(d.n);
      if (d.scroll && el && el.getBoundingClientRect().width) el.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  });
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a,button,[data-onclick],form");
    if (!a || a.classList.contains("cc-b")) return;
    e.preventDefault(); e.stopPropagation();
    if (a.tagName === "A") parent.postMessage({ cc: "nav", href: a.getAttribute("href") }, "*");
  }, true);
  document.addEventListener("submit", function (e) { e.preventDefault(); }, true);
  addEventListener("resize", draw);
  parent.postMessage({ cc: "ready" }, "*");
})();
