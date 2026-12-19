// Shared helpers: line chart in plain SVG, number formatting.
const NS = 'http://www.w3.org/2000/svg';
const fmt = (n) => n.toLocaleString('en-US');
const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
};
const toT = (s) => Date.parse(s + 'T00:00:00Z');

function niceTicks(lo, hi, n) {
  const step0 = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v);
  return out;
}

/* series: [{name, points: [[date, elo, sigma?]], hi?}] */
function lineChart(box, series, opt = {}) {
  const draw = () => {
    box.querySelectorAll('svg, .tip, .empty').forEach((n) => n.remove());
    if (!series.length) {
      const e = document.createElement('p'); e.className = 'empty'; e.textContent = opt.empty || 'No data'; box.appendChild(e);
      if (opt.onhighlight) opt.onhighlight(new Set());
      return;
    }
    const W = box.clientWidth, H = opt.height || Math.max(300, Math.min(460, W * 0.5));
    const labelW = opt.labels ? Math.min(150, W * 0.24) : 0;
    const m = { t: 10, r: 12 + labelW, b: 26, l: 42 };
    const all = series.flatMap((s) => s.points);
    const t0 = opt.domain ? toT(opt.domain[0]) : Math.min(...all.map((p) => toT(p[0])));
    const t1 = opt.domain ? toT(opt.domain[1]) : Math.max(...all.map((p) => toT(p[0])));
    let y0 = Math.min(...all.map((p) => p[1] - (opt.band ? p[2] : 0))), y1 = Math.max(...all.map((p) => p[1] + (opt.band ? p[2] : 0)));
    const pad = (y1 - y0) * 0.06 + 5; y0 -= pad; y1 += pad;
    const x = (t) => m.l + (t - t0) / (t1 - t0 || 1) * (W - m.l - m.r);
    const y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opt.label || 'Rating history' }, box);
    const grid = el('g', { class: 'grid' }, svg), axis = el('g', { class: 'axis' }, svg);
    for (const v of niceTicks(y0, y1, 5)) {
      el('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }, grid);
      el('text', { x: m.l - 8, y: y(v) + 4, 'text-anchor': 'end' }, axis).textContent = v;
    }
    const ya = new Date(t0).getUTCFullYear(), yb = new Date(t1).getUTCFullYear();
    const every = Math.ceil((yb - ya + 1) / Math.max(2, Math.floor((W - m.l - m.r) / 70)));
    for (let yr = ya + 1; yr <= yb; yr++) {
      if ((yr - ya - 1) % every) continue;
      const t = Date.UTC(yr, 0, 1); if (t > t1) break;
      el('line', { x1: x(t), x2: x(t), y1: H - m.b, y2: H - m.b + 4 }, axis);
      el('text', { x: x(t), y: H - 6, 'text-anchor': 'middle' }, axis).textContent = yr;
    }
    el('line', { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b }, axis);
    const path = (pts) => pts.map((p, i) => `${i ? 'L' : 'M'}${x(toT(p[0])).toFixed(1)},${y(p[1]).toFixed(1)}`).join('');
    if (opt.band) {
      const s = series[0].points;
      const d = s.map((p, i) => `${i ? 'L' : 'M'}${x(toT(p[0])).toFixed(1)},${y(p[1] + p[2]).toFixed(1)}`).join('') +
        s.slice().reverse().map((p) => `L${x(toT(p[0])).toFixed(1)},${y(p[1] - p[2]).toFixed(1)}`).join('') + 'Z';
      el('path', { d, fill: 'var(--gold-soft)' }, svg);
    }
    const rule = el('line', { y1: m.t, y2: H - m.b, stroke: 'var(--axis)', 'stroke-dasharray': '3 3', visibility: 'hidden' });
    const lines = [], labels = [];
    const col = (s) => s.color || (s.hi ? 'var(--gold-ink)' : 'var(--gray-line)');
    const order = series.map((s, i) => i).sort((a, b) => (series[a].hi ? 1 : 0) - (series[b].hi ? 1 : 0));
    for (const i of order) {
      const s = series[i];
      lines[i] = el('path', { d: path(s.points), fill: 'none', stroke: col(s), 'stroke-width': s.hi && !s.color ? 2.4 : 1.6, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, svg);
    }
    let cur = null;
    // j = hovered index (or null); box.pinned (a Set filled by a legend) stays emphasised too
    const setHi = (j) => {
      cur = j;
      const on = new Set(box.pinned || []);
      if (j != null) on.add(j);
      series.forEach((s, i) => {
        const hit = on.has(i);
        lines[i].setAttribute('stroke-width', hit ? 3.2 : (s.hi && !s.color ? 2.4 : 1.6));
        lines[i].style.opacity = on.size === 0 || hit ? 1 : 0.13;
      });
      for (const i of on) svg.insertBefore(lines[i], rule);
      if (j != null) svg.insertBefore(lines[j], rule);
      if (opt.onhighlight) opt.onhighlight(on);
    };
    box.highlight = (j) => setHi(j);
    const tip = document.createElement('div'); tip.className = 'tip'; box.appendChild(tip);
    svg.appendChild(rule);
    const hit = el('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' }, svg);
    hit.addEventListener('pointermove', (ev) => {
      const r = svg.getBoundingClientRect(), mx = (ev.clientX - r.left) * W / r.width, my = (ev.clientY - r.top) * H / r.height;
      const t = t0 + (mx - m.l) / (W - m.l - m.r) * (t1 - t0);
      let best = null;
      series.forEach((s, i) => {
        let k = s.points.findIndex((p) => toT(p[0]) > t) - 1; if (k < -1) k = s.points.length - 1; if (k < 0) return;
        const p = s.points[k], d = Math.abs(y(p[1]) - my);
        if (!best || d < best.d) best = { i, p, d };
      });
      if (!best) return;
      if (series.length > 1) setHi(best.i);
      rule.setAttribute('x1', mx); rule.setAttribute('x2', mx); rule.setAttribute('visibility', 'visible');
      const s = series[best.i];
      tip.innerHTML = '';
      const a = document.createElement('div'); a.className = 'tn'; a.textContent = best.p[0]; tip.appendChild(a);
      if (series.length > 1) {
        const nm = document.createElement('div'); const sw = document.createElement('i'); sw.style.background = col(s);
        nm.appendChild(sw); nm.appendChild(document.createTextNode(s.name)); tip.appendChild(nm);
      }
      const b = document.createElement('div'); b.className = 'tv';
      b.textContent = best.p[1] + (best.p[2] != null ? ` ±${best.p[2]}` : '');
      tip.appendChild(b);
      tip.classList.add('on');
      const px = mx / W * box.clientWidth, tw = tip.offsetWidth;
      tip.style.left = Math.min(px + 14, box.clientWidth - tw) + 'px';
      tip.style.top = Math.max(0, my / H * r.height - 50) + 'px';
    });
    hit.addEventListener('pointerleave', () => { tip.classList.remove('on'); rule.setAttribute('visibility', 'hidden'); setHi(null); });
    if (opt.onclick) hit.addEventListener('click', () => { if (cur != null) opt.onclick(series[cur]); });
    setHi(null);
  };
  box.setSeries = (s) => { series = s; draw(); };
  draw();
  let w = box.clientWidth;
  new ResizeObserver(() => { if (box.clientWidth !== w) { w = box.clientWidth; draw(); } }).observe(box);
}
