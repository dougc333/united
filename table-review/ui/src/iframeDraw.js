// Runs INSIDE the srcDoc iframe of the PDF pane (imported as raw text by main.jsx).
// Draw table boxes on the page images, resize them by their corner handles, delete them with ×.
// Boxes are reported to the parent as {page, bbox:[x0,y0,x1,y1]} in PDF points, origin top-left.
let draw = false, cur = null, boxes = [], sel = null;
const MIN = 0.012; // smallest box side, as a fraction of the page
const rep = () => parent.postMessage({ type: "boxes", selected: !!sel, boxes: boxes.map((b) => ({ page: b.page, bbox: b.bbox })) }, "*");
function select(rec) {   // the selected green box is the one the parent's "delete selected box" button removes
  if (sel) sel.el.classList.remove("sel");
  sel = rec || null;
  if (sel) sel.el.classList.add("sel");
}
function remove(rec) {
  rec.el.remove();
  if (rec.from) rec.from.style.display = "";
  (rec.dups || []).forEach((q) => (q.style.display = ""));
  boxes = boxes.filter((q) => q !== rec);
  if (sel === rec) sel = null;
  renumber();
  rep();
}
const renumber = () => boxes.forEach((q, i) => (q.el.dataset.n = i + 1));

function paint(rec) {
  const [a, b, c, d] = rec.f;
  Object.assign(rec.el.style, { left: a * 100 + "%", top: b * 100 + "%", width: (c - a) * 100 + "%", height: (d - b) * 100 + "%" });
  const w = +rec.pg.dataset.w, h = +rec.pg.dataset.h;
  rec.bbox = [a * w, b * h, c * w, d * h].map((v) => Math.round(v * 100) / 100);
}

function make(pg, fx, fy) {
  const el = document.createElement("div");
  el.className = "user";
  for (const c of ["nw", "ne", "sw", "se"]) {
    const h = document.createElement("div");
    h.className = "h " + c;
    h.dataset.c = c;
    el.appendChild(h);
  }
  const x = document.createElement("span");
  x.className = "x";
  x.textContent = "×";
  x.title = "delete this box";
  x.onmousedown = (e) => e.stopPropagation();
  el.appendChild(x);
  pg.appendChild(el);
  const rec = { pg, page: +pg.dataset.page, f: [fx, fy, fx, fy], el, bbox: [0, 0, 0, 0] };
  x.onclick = (e) => {
    e.stopPropagation();
    remove(rec);
  };
  paint(rec);
  return rec;
}

const frac = (e, pg) => {
  const r = pg.getBoundingClientRect();
  return [Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1), Math.min(Math.max((e.clientY - r.top) / r.height, 0), 1)];
};

addEventListener("message", (e) => {
  const m = e.data || {};
  if (m.type === "draw") {
    draw = !!m.on;
    document.body.style.cursor = draw ? "crosshair" : "";
  }
  if (m.type === "delsel" && sel) remove(sel);
  if (m.type === "clear") {
    boxes.forEach((b) => { if (b.from) b.from.style.display = ""; (b.dups || []).forEach((q) => (q.style.display = "")); });
    document.querySelectorAll(".user").forEach((x) => x.remove());
    boxes = [];
    sel = null;
    rep();
  }
});

document.addEventListener("mousedown", (e) => {
  const h = e.target.closest(".h");
  if (h) {  // resizing works whether or not draw mode is on
    e.preventDefault();
    let rec = boxes.find((b) => b.el === h.parentElement);
    const auto = h.parentElement.classList.contains("box");
    if (!rec && auto) {  // an automatic (blue/red) box becomes an editable green box only once the pointer actually drags
      cur = { mode: "adopt", o: h.parentElement, corner: h.dataset.c, x: e.clientX, y: e.clientY };
      return;
    }
    if (rec) { select(rec); cur = { mode: "resize", rec, corner: h.dataset.c }; }
    return;
  }
  const ub = e.target.closest(".user");
  if (ub && !draw) { select(boxes.find((b) => b.el === ub)); rep(); return; }
  if (!draw) return;
  const pg = e.target.closest(".pg");
  if (!pg) return;
  e.preventDefault();
  const [fx, fy] = frac(e, pg);
  const nr = make(pg, fx, fy);
  select(nr);
  cur = { mode: "new", rec: nr, ax: fx, ay: fy };
});

document.addEventListener("mousemove", (e) => {
  if (!cur) return;
  if (cur.mode === "adopt") {
    if (Math.hypot(e.clientX - cur.x, e.clientY - cur.y) < 4) return;
    const o = cur.o, pg = o.closest(".pg");
    const f = [parseFloat(o.style.left), parseFloat(o.style.top), parseFloat(o.style.left) + parseFloat(o.style.width), parseFloat(o.style.top) + parseFloat(o.style.height)].map((v) => v / 100);
    const rec = make(pg, f[0], f[1]);
    rec.f = f;
    paint(rec);
    boxes.push(rec);
    renumber();
    o.style.display = "none";
    rec.from = o;
    // other automatic boxes with (nearly) the same outline are duplicates of this one: hide them too, so a single box is left to edit
    const geo = (q) => [parseFloat(q.style.left), parseFloat(q.style.top), parseFloat(q.style.left) + parseFloat(q.style.width), parseFloat(q.style.top) + parseFloat(q.style.height)].map((v) => v / 100);
    rec.dups = [...pg.querySelectorAll(".box")].filter((q) => q !== o && q.style.display !== "none" && geo(q).every((v, i) => Math.abs(v - f[i]) < 0.02));
    rec.dups.forEach((q) => (q.style.display = "none"));
    select(rec);
    cur = { mode: "resize", rec, corner: cur.corner };
  }
  const rec = cur.rec;
  const [x, y] = frac(e, rec.pg);
  if (cur.mode === "new") {
    rec.f = [Math.min(x, cur.ax), Math.min(y, cur.ay), Math.max(x, cur.ax), Math.max(y, cur.ay)];
  } else {
    const f = rec.f, c = cur.corner;
    if (c.includes("n")) f[1] = Math.min(y, f[3] - MIN); else f[3] = Math.max(y, f[1] + MIN);
    if (c.includes("w")) f[0] = Math.min(x, f[2] - MIN); else f[2] = Math.max(x, f[0] + MIN);
  }
  paint(rec);
});

document.addEventListener("mouseup", () => {
  if (!cur) return;
  const c = cur;
  cur = null;
  if (c.mode === "adopt") return;   // a plain click on a corner changes nothing
  if (c.mode === "new") {
    const f = c.rec.f;
    if (f[2] - f[0] < MIN || f[3] - f[1] < MIN) {
      c.rec.el.remove();
      return;
    }
    boxes.push(c.rec);
    renumber();
  }
  rep();
});
