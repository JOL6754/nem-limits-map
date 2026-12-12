// A small runtime for the map page: loads data/*.json, works out derived
// values, redraws on changes and checks for new data every minute.
// It mirrors the few calls the page uses: dash.data, dash.calc, dash.draw,
// dash.onData, dash.params, dash.setParams.
(function () {
  'use strict';
  // A page can name its own files (and which of them change with each update) before
  // loading this script.
  var FILES = window.DASH_FILES || {
    'static.json': ['stations', 'elements', 'geo', 'generators'],
    'live.json': ['intervals', 'flows', 'binding', 'localprices', 'near', 'limits', 'meta'],
  };
  var LIVE = window.DASH_LIVE || ['live.json'];
  var CHECK_EVERY_MS = 60 * 1000;
  var store = {};
  var status = {};
  var messages = {};
  var calcs = {};
  var draws = [];
  var listeners = [];
  var memo = {};
  var params = readHash();
  var version = null;
  var lastWidth = 0;

  Object.keys(FILES).forEach(function (f) { FILES[f].forEach(function (id) { status[id] = 'loading'; }); });

  function readHash() {
    var p = {};
    new URLSearchParams(location.hash.replace(/^#/, '')).forEach(function (v, k) { p[k] = v; });
    return p;
  }
  function writeHash() {
    var q = new URLSearchParams();
    Object.keys(params).forEach(function (k) {
      if (params[k] !== null && params[k] !== undefined && params[k] !== '') q.set(k, params[k]);
    });
    var h = q.toString();
    history.replaceState(null, '', h ? '#' + h : location.pathname + location.search);
  }

  function get(id) {
    if (calcs[id]) {
      if (Object.prototype.hasOwnProperty.call(memo, id)) return memo[id];
      var c = calcs[id];
      var ins = c.inputs.map(get);
      var res;
      if (ins.some(function (r) { return r.status === 'error'; })) res = { status: 'error', data: null };
      else if (ins.some(function (r) { return r.status !== 'ok'; })) res = { status: 'loading', data: null };
      else {
        try { res = { status: 'ok', data: c.fn.apply(null, ins.map(function (r) { return r.data; })) }; }
        catch (e) { console.error('calc ' + id, e); res = { status: 'error', data: null, message: String(e) }; }
      }
      memo[id] = res;
      return res;
    }
    if (!status[id]) return { status: 'missing', data: [] };
    return { status: status[id], data: status[id] === 'ok' ? store[id] : [], message: messages[id] || '' };
  }

  function run() {
    memo = {};
    listeners.forEach(function (fn) { try { fn(); } catch (e) { console.error('onData', e); } });
    draws.forEach(function (d) {
      document.querySelectorAll('[data-draw="' + d.name + '"]').forEach(function (el) {
        if (el.closest('[hidden]')) return;
        try {
          if (typeof d.spec === 'function') d.spec(el);
          else {
            if (!el.__mounted) {
              el.replaceChildren();
              el.__made = d.spec.mount ? d.spec.mount(el) : null;
              el.__mounted = true;
            }
            if (d.spec.update) d.spec.update(el, el.__made);
          }
        } catch (e) { console.error('draw ' + d.name, e); }
      });
    });
  }

  function load(file) {
    // files that change with each update are always fetched fresh; the others may come from the browser's cache
    var live = LIVE.indexOf(file) >= 0;
    return fetch('data/' + file + (live ? '?t=' + Date.now() : ''), live ? { cache: 'no-store' } : {})
      .then(function (r) { if (!r.ok) throw new Error(r.status + ' ' + r.statusText); return r.json(); })
      .then(function (json) {
        FILES[file].forEach(function (id) {
          var v = json[id];
          store[id] = Array.isArray(v) ? v : (v && typeof v === 'object') ? [v] : [];
          status[id] = 'ok';
          messages[id] = '';
        });
        if (file === 'live.json' && json.meta) version = json.meta.latest;
      })
      .catch(function (e) {
        FILES[file].forEach(function (id) {
          if (status[id] !== 'ok') status[id] = 'error';
          messages[id] = String(e.message || e);
        });
      });
  }

  var checking = false;
  function check(force) {
    if (checking) return Promise.resolve();
    checking = true;
    return fetch('data/version.json?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (v) {
        if (force || !v || v.latest !== version) return Promise.all(LIVE.map(load)).then(run);
        run(); // refresh "minutes ago"
      })
      .catch(function () { run(); })
      .then(function () { checking = false; });
  }

  window.dash = {
    data: get,
    calc: function (id, spec) { calcs[id] = spec; },
    loader: function () {},
    draw: function (name, spec) { if (spec === undefined) { run(); return; } draws.push({ name: name, spec: spec }); },
    onData: function (fn) { listeners.push(fn); },
    params: function () { return params; },
    setParams: function (p) {
      Object.keys(p).forEach(function (k) { if (p[k] === null || p[k] === undefined) delete params[k]; else params[k] = p[k]; });
      writeHash();
      run();
    },
    resetParams: function () { params = {}; writeHash(); run(); },
    colors: ['#257de0', '#f47230', '#00b894'],
    refresh: function () { return check(true); },
    setLink: function () {},
    checkNow: function () { return check(true); },
  };

  window.addEventListener('hashchange', function () { params = readHash(); run(); });
  window.addEventListener('resize', function () {
    var w = document.documentElement.clientWidth;
    if (w === lastWidth) return;
    lastWidth = w;
    clearTimeout(window.__dashResize);
    window.__dashResize = setTimeout(run, 120);
  });
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'visible') check(false); });
  setInterval(function () { if (document.visibilityState === 'visible') check(false); }, CHECK_EVERY_MS);

  document.addEventListener('DOMContentLoaded', function () {
    lastWidth = document.documentElement.clientWidth;
    run();
    Promise.all(Object.keys(FILES).map(load)).then(run);
  });
})();
