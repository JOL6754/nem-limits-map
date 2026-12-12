// The live network map: Geoscience Australia's line routes on a zoomable map, with the lines that
// binding limits protect in red and lines close to a limit in amber. Loaded as a module after
// dash-lite.js and the page's helpers (window.ln*).
import * as L from './vendor/leaflet/src/Leaflet.js';

const C = window.lnConst;
const AREAS = {
  corridor: [[-39.7, 137.4], [-31.8, 151.5]],
  sa: [[-38.3, 135.5], [-32.1, 141.2]],
  vic: [[-43.7, 140.9], [-35.9, 150.0]],
  nsw: [[-36.9, 143.0], [-32.3, 151.5]],
};
const PALETTE = {
  light: { 500: '#2c3e7a', 330: '#2f6fb6', 275: '#16867f', 220: '#4f8a3a', 132: '#868e96', 110: '#a5abb2', other: '#b4b9bf',
    hot: '#e03131', close: '#f08c00', out: '#9c36b5', casing: '#ffffff', sub: '#495057' },
  dark: { 500: '#8da2ff', 330: '#5c9ded', 275: '#38b2a6', 220: '#78b35f', 132: '#8b949c', 110: '#6f777e', other: '#5f666c',
    hot: '#ff6b6b', close: '#ffa94d', out: '#da77f2', casing: '#191919', sub: '#ced4da' },
};
const WEIGHT = { 500: 3.2, 400: 3.0, 330: 2.8, 275: 2.6, 220: 2.2, 150: 1.8, 132: 1.6, 110: 1.4 };
const darkQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
const isDark = () => !!(darkQuery && darkQuery.matches);
const pal = () => (isDark() ? PALETTE.dark : PALETTE.light);
const kvColor = (kv) => pal()[kv] || pal().other;
const kvWeight = (kv) => WEIGHT[kv] || 1.3;
const TILES = (style) => 'https://{s}.basemaps.cartocdn.com/' + style + '/{z}/{x}/{y}{r}.png';
const BASEMAP_CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>';
const GA_CREDIT = 'Lines &copy; <a href="https://www.ga.gov.au/">Geoscience Australia</a> (CC BY 4.0)';

function esc(s) {
  return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function data(id) { const d = dash.data(id); return d.status === 'ok' ? d.data || [] : []; }
function ready(...ids) { return ids.every((id) => dash.data(id).status === 'ok'); }

// Google encoded polyline (precision 5) -> [[lat, lon], ...]
function decode(s) {
  const out = [];
  let i = 0, lat = 0, lon = 0;
  while (i < s.length) {
    for (let k = 0; k < 2; k++) {
      let shift = 0, result = 0, b;
      do { b = s.charCodeAt(i++) - 63; result |= (b & 0x1f) << shift; shift += 5; } while (b >= 0x20);
      const d = result & 1 ? ~(result >> 1) : result >> 1;
      if (k === 0) lat += d; else lon += d;
    }
    out.push([lat / 1e5, lon / 1e5]);
  }
  return out;
}
const sketchOf = (e) => String(e.coords || '').split(' ').filter(Boolean).map((p) => { const [x, y] = p.split(',').map(Number); return [y, x]; });

// ---------- the network: drawn elements, their Geoscience Australia routes, and what's happening on them ----------
let net = null;
function network() {
  const key = [dash.data('elements').status, dash.data('galines').status, dash.data('matches').status, dash.data('snaps').status,
    dash.data('stations').status, (data('netmeta')[0] || {}).matchKey, data('elements').length].join('|');
  if (net && net.key === key) return net;
  const el = {};
  data('elements').forEach((e) => { el[e.id] = e; });
  const ga = data('galines').map((g) => ({ n: g.n, kv: g.kv, quiet: !!g.u, parts: (g.p || []).map(decode) }));
  const match = {}, users = {};
  data('matches').forEach((m) => {
    match[m.id] = { f: m.f || [], how: m.how };
    (m.f || []).forEach((i) => { (users[i] = users[i] || []).push(m.id); });
  });
  const stations = {};
  data('stations').forEach((s) => { stations[s.id] = [s.lat, s.lon]; });
  data('snaps').forEach((s) => { stations[s.id] = [s.lat, s.lon]; });
  net = { key, el, ga, match, users, stations };
  return net;
}

function routeOf(eid) {
  const N = network();
  const m = N.match[eid];
  const e = N.el[eid];
  if (e && e.kind === 'tx') {
    const sid = (String(e.coords).split(' ')[0] || '');
    const at = sketchOf(e)[0];
    return { parts: at ? [[at]] : [], sketched: false, tx: true, sid };
  }
  if (m && m.f.length && N.ga.length) return { parts: m.f.flatMap((i) => (N.ga[i] ? N.ga[i].parts : [])), sketched: false };
  return { parts: e ? [sketchOf(e)] : [], sketched: true };
}

function statusNow() {
  const iv = window.lnIv();
  const N = network();
  const hot = {}, out = {}, close = {}, flows = {};
  const push = (map, list, l) => String(list || '').split(' ').filter(Boolean).forEach((id) => { (map[id] = map[id] || []).push(l); });
  data('limitsNow').forEach((l) => { push(hot, l.monitored, l); push(out, l.outage, l); });
  data('closeNow').forEach((l) => push(close, l.monitored, l));
  data('flows').forEach((f) => { if (f.iv === iv) flows[f.ic] = f; });
  const items = {};
  Object.values(N.el).forEach((e) => {
    const f = e.ic ? flows[e.ic] : null;
    const atCap = !!f && (f.state === 'at limit' || f.state === 'held');
    const pct = window.lnLinkPct(f);
    const it = { e, hot: hot[e.id] || [], out: out[e.id] || [], close: e.ic ? [] : close[e.id] || [], flow: f, pct };
    it.level = it.out.length ? 'out' : (it.hot.length || atCap) ? 'hot' : (e.ic ? pct !== null && pct >= C.closePct : it.close.length > 0) ? 'close' : '';
    items[e.id] = it;
  });
  return { iv, items, flows };
}

function flowText(f) {
  if (!f) return '';
  const pct = window.lnLinkPct(f);
  return f.state === 'free' ? (pct === null ? 'below its limit' : pct + '% of limit') : f.state === 'at minimum' ? 'at its minimum' : f.state;
}

function popupHtml(eid, S) {
  const N = network();
  const e = N.el[eid];
  if (!e) return '';
  const it = S.items[eid] || { hot: [], close: [], out: [] };
  const kind = e.kind === 'dc' ? ' DC' : e.kind === 'tx' ? ' transformer' : '';
  let h = '<b>' + esc(e.name) + '</b> <span class="nm-pmuted">' + (e.number ? 'line ' + esc(e.number) + ' · ' : '') + (e.kv ? e.kv + ' kV' : '') + kind + '</span>';
  if (it.flow) {
    const f = it.flow;
    h += '<div>' + esc(f.name) + ': ' + window.lnFmt(f.mw) + ' MW ' + esc(f.dir) + ', ' + esc(flowText(f)) + (f.limit !== null && f.limit !== undefined ? ' (limit ' + window.lnFmt(f.limit) + ' MW)' : '') + '</div>';
  }
  const list = (rows, fn) => '<ul>' + rows.slice(0, 6).map(fn).join('') + (rows.length > 6 ? '<li class="nm-pmuted">and ' + (rows.length - 6) + ' more</li>' : '') + '</ul>';
  if (it.out.length) h += '<div class="nm-pout">Out of service</div>' + list(it.out, (l) => '<li>' + esc(l.what) + ' <span class="nm-pmuted">' + esc(l.id) + '</span></li>');
  if (it.hot.length) h += '<div class="nm-phot">At a limit now</div>' + list(it.hot, (l) => '<li>' + esc(l.what) + ' <span class="nm-pmuted">' + esc(l.id) + ' · ' + window.lnMoney(l.mv) + '/MWh</span></li>');
  else if (it.level === 'hot' && it.flow) h += '<div class="nm-phot">The link is at its limit</div>';
  if (it.close.length) h += '<div class="nm-pclose">Close to a limit</div>' + list(it.close, (l) => '<li>' + esc(l.what) + ' <span class="nm-pmuted">' + esc(l.id) + ' · ' + window.lnFmt(l.gap, 1) + ' from binding</span></li>');
  else if (it.level === 'close' && it.flow) h += '<div class="nm-pclose">Using ' + it.pct + '% of its limit</div>';
  if (!it.level) h += '<div class="nm-pmuted">No limit on this line is binding or close now.</div>';
  const r = routeOf(eid);
  if (!r.tx) {
    const names = (N.match[eid] ? N.match[eid].f : []).map((i) => (N.ga[i] || {}).n).filter(Boolean);
    h += '<div class="nm-pmuted">' + (r.sketched ? 'Route sketched: not found in Geoscience Australia’s data.'
      : 'Route: Geoscience Australia' + (names.length ? ' (' + esc([...new Set(names)].slice(0, 3).join('; ')) + ')' : '') + '.') + '</div>';
  }
  return h;
}

function gaPopupHtml(i) {
  const N = network();
  const g = N.ga[i] || {};
  return '<b>' + esc(g.n || 'Transmission line') + '</b> <span class="nm-pmuted">' + (g.kv ? g.kv + ' kV' : '') + '</span>'
    + '<div class="nm-pmuted">No limit on this line is tracked here. Geoscience Australia data.</div>';
}

function midpoint(parts) {
  let best = null, bestLen = -1;
  parts.forEach((ll) => {
    let len = 0;
    for (let k = 1; k < ll.length; k++) len += Math.hypot(ll[k][0] - ll[k - 1][0], ll[k][1] - ll[k - 1][1]);
    if (len > bestLen) { bestLen = len; best = ll; }
  });
  if (!best || !best.length) return null;
  if (best.length === 1) return best[0];
  let half = bestLen / 2;
  for (let k = 1; k < best.length; k++) {
    const d = Math.hypot(best[k][0] - best[k - 1][0], best[k][1] - best[k - 1][1]);
    if (d >= half) { const t = d ? half / d : 0; return [best[k - 1][0] + t * (best[k][0] - best[k - 1][0]), best[k - 1][1] + t * (best[k][1] - best[k - 1][1])]; }
    half -= d;
  }
  return best[best.length - 1];
}

// ---------- the map ----------
let M = null; // { map, renderer, base, status, flows, subs, ... }

function setTiles() {
  if (M.tiles) M.map.removeLayer(M.tiles);
  if (M.labels) M.map.removeLayer(M.labels);
  const style = isDark() ? 'dark' : 'light';
  M.tiles = L.tileLayer(TILES(style + '_nolabels'), { subdomains: 'abcd', maxZoom: 19, attribution: BASEMAP_CREDIT }).addTo(M.map);
  M.labels = L.tileLayer(TILES(style + '_only_labels'), { subdomains: 'abcd', maxZoom: 19, pane: 'labels' }).addTo(M.map);
}

function openAt(eid, latlng) {
  const S = statusNow();
  L.popup({ maxWidth: 300, autoPanPadding: [12, 12] }).setLatLng(latlng).setContent(popupHtml(eid, S)).openOn(M.map);
}

function buildBase() {
  const N = network();
  const key = N.key + '|' + (isDark() ? 'd' : 'l');
  if (M.baseKey === key) return;
  M.baseKey = key;
  M.base.clearLayers();
  M.subs.clearLayers();
  if (N.ga.length) {
    // thinnest first so the main lines sit on top
    const order = N.ga.map((g, i) => i).sort((a, b) => (N.ga[a].kv || 0) - (N.ga[b].kv || 0));
    order.forEach((i) => {
      const g = N.ga[i];
      // under construction or out of service in Geoscience Australia's copy: only where it carries a tracked line
      if (g.quiet && !(N.users[i] && N.users[i].length)) return;
      g.parts.forEach((ll) => {
        const line = L.polyline(ll, { renderer: M.renderer, color: kvColor(g.kv), weight: kvWeight(g.kv), opacity: 0.85, lineCap: 'round', lineJoin: 'round' });
        line.on('click', (ev) => {
          const users = N.users[i];
          if (users && users.length) openAt(users[0], ev.latlng);
          else L.popup({ maxWidth: 280 }).setLatLng(ev.latlng).setContent(gaPopupHtml(i)).openOn(M.map);
        });
        line.addTo(M.base);
      });
    });
    data('gasubs').forEach((s) => {
      L.circleMarker([s.lat, s.lon], { renderer: M.renderer, radius: 3, weight: 1, color: pal().sub, fillColor: pal().casing, fillOpacity: 1 })
        .bindPopup('<b>' + esc(s.n || 'Substation') + '</b> <span class="nm-pmuted">' + (s.kv ? s.kv + ' kV' : '') + ' substation</span>')
        .addTo(M.subs);
    });
  } else {
    // no Geoscience Australia copy: draw the sketched network instead
    Object.values(N.el).filter((e) => e.kind !== 'tx').forEach((e) => {
      const line = L.polyline(sketchOf(e), { renderer: M.renderer, color: kvColor(e.kv), weight: kvWeight(e.kv), opacity: 0.85, dashArray: e.kind === 'dc' ? '6 5' : null });
      line.on('click', (ev) => openAt(e.id, ev.latlng));
      line.addTo(M.base);
    });
  }
  toggleSubs();
}

function toggleSubs() {
  const want = M.map.getZoom() >= 8;
  if (want && !M.map.hasLayer(M.subs)) M.subs.addTo(M.map);
  if (!want && M.map.hasLayer(M.subs)) M.map.removeLayer(M.subs);
}

function drawStatus(S) {
  M.status.clearLayers();
  const P = pal();
  const order = { close: 0, out: 1, hot: 2 };
  Object.values(S.items).filter((it) => it.level).sort((a, b) => order[a.level] - order[b.level]).forEach((it) => {
    const r = routeOf(it.e.id);
    const color = P[it.level];
    if (r.tx) {
      const at = r.parts[0] && r.parts[0][0];
      if (!at) return;
      const ring = L.circleMarker(at, { renderer: M.renderer, radius: 9, weight: 3, color, fill: true, fillOpacity: 0, opacity: 0.95 });
      ring.on('click', (ev) => openAt(it.e.id, ev.latlng));
      ring.addTo(M.status);
      return;
    }
    const w = it.e.kv >= 275 || it.e.ic ? 5 : 4;
    r.parts.forEach((ll) => {
      if (ll.length < 2) return;
      L.polyline(ll, { renderer: M.renderer, color: P.casing, weight: w + 4, opacity: 0.9, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(M.status);
      const line = L.polyline(ll, { renderer: M.renderer, color, weight: w, opacity: 0.95, lineCap: 'round', lineJoin: 'round',
        dashArray: it.level === 'out' ? '9 7' : r.sketched ? '1 7' : null });
      line.on('click', (ev) => openAt(it.e.id, ev.latlng));
      line.addTo(M.status);
    });
  });
}

function drawFlows(S) {
  M.flows.clearLayers();
  const N = network();
  C.linkOrder.forEach((ic) => {
    const f = S.flows[ic];
    if (!f) return;
    const e = Object.values(N.el).find((x) => x.flowLabel === ic) || Object.values(N.el).find((x) => x.ic === ic);
    if (!e) return;
    const at = midpoint(routeOf(e.id).parts);
    if (!at) return;
    const it = S.items[e.id] || {};
    const cls = it.level === 'hot' ? ' nm-hot' : it.level === 'close' ? ' nm-close' : '';
    const html = '<div class="nm-flowin' + cls + '">' + esc(f.name) + ' ' + window.lnFmt(f.mw) + ' MW<small>' + esc(f.dir) + ' · ' + esc(flowText(f)) + '</small></div>';
    const mk = L.marker(at, { icon: L.divIcon({ className: 'nm-flow', html, iconSize: null }), pane: 'flows', keyboard: false,
      pri: it.level === 'hot' ? 2 : it.level === 'close' ? 1 : 0 });
    mk.on('click', () => openAt(e.id, at));
    mk.addTo(M.flows);
  });
  declutter();
}

// Move link labels up or down so they don't sit on each other; the busiest links keep their place.
function declutter() {
  const marks = [];
  M.flows.eachLayer((mk) => { const el = mk.getElement(); if (el && el.firstElementChild) marks.push({ inner: el.firstElementChild, pri: mk.options.pri || 0 }); });
  marks.sort((a, b) => b.pri - a.pri);
  const boxes = [];
  const hits = (q) => boxes.some((b) => q.x < b.x + b.w && b.x < q.x + q.w && q.y < b.y + b.h && b.y < q.y + q.h);
  marks.forEach((m) => {
    m.inner.style.transform = '';
    const r = m.inner.getBoundingClientRect();
    const step = r.height + 3;
    const dy = [0, -step, step, -2 * step, 2 * step, -3 * step, 3 * step].find((d) => !hits({ x: r.left, y: r.top + d, w: r.width, h: r.height }));
    const use = dy === undefined ? 0 : dy;
    if (use) m.inner.style.transform = 'translate(-50%, calc(-50% + ' + use + 'px))';
    boxes.push({ x: r.left, y: r.top + use, w: r.width, h: r.height });
  });
}

function focusElement(ids, scroll = true) {
  if (!M) return;
  const list = (Array.isArray(ids) ? ids : String(ids).split(' ')).filter((id) => network().el[id]);
  const routes = list.map(routeOf);
  const pts = routes.flatMap((r) => r.parts.flat());
  if (!pts.length) return;
  M.map.fitBounds(L.latLngBounds(pts).pad(0.5), { maxZoom: 10 });
  const r = routes[0];
  const at = r.tx ? r.parts[0][0] : midpoint(r.parts) || pts[0];
  setTimeout(() => openAt(list[0], at), 350);
  if (scroll) document.getElementById('netmap').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

dash.draw('netmap', {
  mount(el) {
    const map = L.map(el, { preferCanvas: true, zoomSnap: 0.25, zoomDelta: 0.5, minZoom: 4, maxZoom: 13, worldCopyJump: false });
    map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
    map.attributionControl.addAttribution(GA_CREDIT);
    map.createPane('labels').style.zIndex = 450;
    map.getPane('labels').style.pointerEvents = 'none';
    map.createPane('flows').style.zIndex = 650;
    M = { map, renderer: L.canvas({ padding: 0.3, tolerance: 7 }), base: L.layerGroup().addTo(map), status: L.layerGroup().addTo(map),
      flows: L.layerGroup().addTo(map), subs: L.layerGroup(), baseKey: null, area: null, tiles: null, labels: null };
    setTiles();
    if (darkQuery && darkQuery.addEventListener) darkQuery.addEventListener('change', () => { setTiles(); M.baseKey = null; dash.draw('netmap'); });
    map.on('zoomend', () => { toggleSubs(); declutter(); });
    map.fitBounds(AREAS.corridor);
    return M;
  },
  update() {
    if (!M) return;
    M.map.invalidateSize();
    const p = dash.params() || {};
    const area = AREAS[p.area] ? p.area : 'corridor';
    if (M.area !== area) { M.map.fitBounds(AREAS[area], { animate: M.area !== null }); M.area = area; }
    if (!ready('elements') || dash.data('galines').status === 'loading') return;
    buildBase();
    if (!ready('intervals', 'limits', 'flows')) return;
    const S = statusNow();
    drawStatus(S);
    drawFlows(S);
    if (p.at && M.focused !== p.at) { M.focused = p.at; focusElement(p.at, false); }
  },
});

// One row per line, except that a link between regions with several sections is one row.
function listItems(S) {
  const rank = { hot: 0, out: 1, close: 2 };
  const groups = {};
  Object.values(S.items).filter((it) => it.level).forEach((it) => {
    const key = it.e.ic && it.e.kind !== 'tx' ? 'ic:' + it.e.ic : it.e.id;
    const g = groups[key];
    if (!g) { groups[key] = { ...it, ids: [it.e.id], name: it.e.ic && it.flow ? it.flow.name : it.e.name + (it.e.number ? ' (line ' + it.e.number + ')' : '') }; return; }
    g.ids.push(it.e.id);
    if (rank[it.level] < rank[g.level]) g.level = it.level;
    const seen = new Set(g.hot.map((l) => l.id));
    g.hot = g.hot.concat(it.hot.filter((l) => !seen.has(l.id)));
  });
  const top = (g) => Math.max(0, ...g.hot.map((l) => Math.abs(l.mv)));
  return Object.values(groups).sort((a, b) => rank[a.level] - rank[b.level] || top(b) - top(a) || a.name.localeCompare(b.name));
}

dash.draw('nm-list', (el) => {
  if (!ready('elements', 'intervals', 'limits', 'flows')) {
    const li = document.createElement('li');
    li.className = 'nm-empty';
    li.textContent = dash.data('limits').status === 'error' ? 'The data didn’t load.' : 'Loading…';
    el.replaceChildren(li);
    return;
  }
  const S = statusNow();
  const items = listItems(S);
  if (!items.length) {
    const li = document.createElement('li');
    li.className = 'nm-empty';
    li.textContent = 'No drawn line is at or close to a limit in this interval.';
    el.replaceChildren(li);
    return;
  }
  el.replaceChildren(...items.map((it) => {
    const li = document.createElement('li');
    const b = document.createElement('button');
    b.type = 'button';
    const dot = document.createElement('span');
    dot.className = 'nm-dot ' + it.level;
    const name = document.createElement('span');
    name.textContent = it.name;
    const mv = document.createElement('span');
    mv.className = 'nm-mv';
    const top = it.hot[0];
    mv.textContent = it.level === 'hot' ? (top ? window.lnMoney(top.mv) + '/MWh' : it.flow ? flowText(it.flow) : 'at a limit')
      : it.level === 'out' ? 'out of service' : it.flow ? it.pct + '% of limit' : 'close';
    const what = document.createElement('span');
    what.className = 'nm-what';
    const lim = it.hot[0] || it.out[0] || it.close[0];
    what.textContent = lim ? lim.what : it.flow ? it.flow.name + ' ' + window.lnFmt(it.flow.mw) + ' MW ' + it.flow.dir + '.' : '';
    b.append(dot, name, mv, what);
    b.addEventListener('click', () => { M && (M.focused = it.ids.join(' ')); dash.setParams({ at: it.ids.join(' ') }); focusElement(it.ids); });
    li.append(b);
    return li;
  }));
});

dash.draw('nm-take', (el) => {
  if (!ready('elements', 'intervals', 'limits', 'flows')) { el.replaceChildren(dash.data('limits').status === 'error' ? 'The data didn’t load.' : '—'); return; }
  const S = statusNow();
  const r = window.lnIntervals().find((x) => x.iv === S.iv) || {};
  const all = Object.values(S.items);
  const lines = all.filter((it) => !it.e.ic);
  const nh = lines.filter((it) => it.level === 'hot').length, nc = lines.filter((it) => it.level === 'close').length;
  const linksAt = [...new Set(all.filter((it) => it.e.ic && it.level === 'hot').map((it) => (it.flow || {}).name).filter(Boolean))];
  const b1 = document.createElement('b'); b1.textContent = nh + (nh === 1 ? ' line' : ' lines');
  const b2 = document.createElement('b'); b2.textContent = String(nc);
  el.replaceChildren('At ' + (r.nem || '—') + ' on ' + (r.day || '—') + ', ', b1, ' had a binding limit and ', b2, ' more were close to one. ',
    linksAt.length ? 'Links at their limit: ' + linksAt.join(', ') + '.' : 'No link between regions was at its limit.');
});

dash.draw('nm-sketchkey', (el) => {
  const N = network();
  el.hidden = !(N.ga.length && Object.values(N.el).some((e) => e.kind !== 'tx' && !(N.match[e.id] && N.match[e.id].f.length)));
});
dash.draw('nm-galine', (el) => {
  const m = data('netmeta')[0] || {};
  el.textContent = '© Commonwealth of Australia (Geoscience Australia)' + (m.fetched ? ', copy of ' + m.fetched.slice(0, 10) : '');
});
dash.draw('nm-matchnote', (el) => {
  const m = data('netmeta')[0] || {};
  const n = Object.values(network().el).filter((e) => e.kind !== 'tx').length;
  el.textContent = m.lines ? m.matched + ' of the ' + n + ' lines this site tracks are matched to a Geoscience Australia route.'
    : 'Geoscience Australia’s data isn’t available right now, so every route is sketched.';
});

dash.draw('netmap');
