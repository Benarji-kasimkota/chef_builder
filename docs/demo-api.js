/* Chef Builder GitHub Pages demo: answers the pages' fetch('/api/...') calls
 * in the browser from sample data recorded by tools/pages_demo/build.py.
 * Nothing leaves the browser. Changes live in sessionStorage only. */
(function () {
  'use strict';
  var D = window.CHEF_DEMO || { responses: {}, foods: {} };
  var R = D.responses;
  var realFetch = window.fetch ? window.fetch.bind(window) : null;
  var ss = (function () { try { return window.sessionStorage; } catch (e) { return null; } })();

  function clone(x) { return x === undefined ? x : JSON.parse(JSON.stringify(x)); }
  function load(k, dflt) {
    if (!ss) return clone(dflt);
    try { var v = ss.getItem('chefdemo:' + k); return v ? JSON.parse(v) : clone(dflt); } catch (e) { return clone(dflt); }
  }
  function save(k, v) { if (ss) try { ss.setItem('chefdemo:' + k, JSON.stringify(v)); } catch (e) {} }
  function rec(key) { var r = R[key]; return r ? clone(r.body) : null; }
  function newId() { return 'demo-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function noteSaved() { if (ss) try { ss.setItem('chefdemo:saved-note', '1'); } catch (e) {} }

  function respond(body, status) {
    var text = typeof body === 'string' ? body : JSON.stringify(body);
    if (typeof Response === 'function') {
      return Promise.resolve(new Response(text, { status: status || 200, headers: { 'Content-Type': 'application/json' } }));
    }
    return Promise.resolve({ ok: (status || 200) < 400, status: status || 200,
      json: function () { return Promise.resolve(JSON.parse(text)); }, text: function () { return Promise.resolve(text); } });
  }
  function slowly(p) { return new Promise(function (res) { setTimeout(function () { res(p); }, 450); }); }

  // Swap the placeholder names recorded at build time for what the visitor typed.
  function fill(obj, map, list) {
    if (typeof obj === 'string') {
      return obj.replace(/__NAME__/g, map.NAME || 'your dish').replace(/__I(\d)__/g, function (_, n) {
        if (!list || !list.length) return 'vegetables';
        return list[(parseInt(n, 10) - 1) % list.length];
      });
    }
    if (Array.isArray(obj)) {
      var out = [];
      for (var i = 0; i < obj.length; i++) {
        var m = typeof obj[i] === 'string' && /^__I(\d)__$/.exec(obj[i]);
        if (m && list && parseInt(m[1], 10) > list.length) continue;  // fewer ingredients than recorded
        out.push(fill(obj[i], map, list));
      }
      return out;
    }
    if (obj && typeof obj === 'object') {
      var o = {};
      for (var k in obj) if (Object.prototype.hasOwnProperty.call(obj, k)) o[k] = fill(obj[k], map, list);
      return o;
    }
    return obj;
  }

  function foodSearch(q) {
    q = (q || '').toLowerCase().trim();
    if (q.length < 2) return [];
    var out = [];
    Object.keys(D.foods).forEach(function (key) {
      var f = D.foods[key];
      var hit = f.name.toLowerCase().indexOf(q) >= 0 ||
        (f.aliases || []).some(function (a) { return a.toLowerCase().indexOf(q) >= 0; });
      if (hit && out.length < 10) {
        out.push({ source: 'local', key: key, name: f.name, serving_size: f.serving_size, serving_unit: f.serving_unit,
          calories: f.calories, protein: f.protein, carbs: f.carbs, fat: f.fat });
      }
    });
    return out;
  }
  function foodDetail(key) {
    var f = D.foods[key];
    if (!f) return null;
    var n = { calories: f.calories, protein: f.protein, carbs: f.carbs, sugar: f.sugar || 0, fiber: f.fiber || 0, fat: f.fat,
      saturated_fat: f.saturated_fat || 0, monounsaturated_fat: f.monounsaturated_fat || 0,
      polyunsaturated_fat: f.polyunsaturated_fat || 0, omega3: f.omega3 || 0, omega6: f.omega6 || 0,
      vitamins: f.vitamins || {}, minerals: f.minerals || {}, amino_acids: f.amino_acids || {} };
    return { name: f.name, serving_size: f.serving_size, serving_unit: f.serving_unit, nutrition: n };
  }

  function parseBody(init) {
    if (!init || init.body == null) return {};
    if (typeof init.body === 'string') { try { return JSON.parse(init.body); } catch (e) { return {}; } }
    return {};
  }

  function handle(method, url, init) {
    var u = new URL(url, 'http://demo.local/');
    var p = u.pathname.replace(/^.*?(\/api\/)/, '/api/');
    var b = parseBody(init);
    var m;

    if (method === 'GET') {
      if (p === '/api/food/search') return respond(foodSearch(u.searchParams.get('q')));
      if (p === '/api/food/detail') {
        var d = foodDetail(u.searchParams.get('key') || '');
        return d ? respond(d) : respond({ error: 'Food not found' }, 404);
      }
      if (p.indexOf('/api/food/barcode/') === 0) {
        return respond({ found: false, error: 'Barcode lookup is off in this demo. Try the search box instead.' });
      }
      if (p === '/api/pantry') return respond(load('pantry', rec('GET /api/pantry') || []));
      if (p === '/api/recipes/saved') return respond(load('saved', rec('GET /api/recipes/saved') || []));
      if (p === '/api/water/today') return respond(load('water', rec('GET /api/water/today')));
      if (p === '/api/progress/history') {
        var days = parseInt(u.searchParams.get('days') || '30', 10);
        var opts = [7, 14, 30, 60, 90, 180, 365], best = 30;
        opts.forEach(function (o) { if (Math.abs(o - days) < Math.abs(best - days)) best = o; });
        return respond(rec('GET /api/progress/history?days=' + best));
      }
      var g = rec('GET ' + p);
      if (g !== null) return respond(g);
      return respond({ error: 'Not available in this demo' }, 404);
    }

    if (method === 'DELETE') {
      if ((m = /^\/api\/pantry\/(.+)$/.exec(p))) {
        if (m[1] === 'clear') { save('pantry', []); return respond({ ok: true }); }
        save('pantry', load('pantry', rec('GET /api/pantry') || []).filter(function (i) { return String(i.id) !== m[1]; }));
        return respond({ ok: true });
      }
      if ((m = /^\/api\/recipes\/saved\/(.+)$/.exec(p))) {
        save('saved', load('saved', rec('GET /api/recipes/saved') || []).filter(function (i) { return String(i.id) !== m[1]; }));
        return respond({ success: true });
      }
      noteSaved();
      return respond({ success: true });
    }

    // POST
    switch (p) {
      case '/api/pantry': {
        var item = { id: newId(), name: String(b.name || '').trim(), quantity: String(b.quantity || '').trim() };
        if (!item.name) return respond({ error: 'Name required' }, 400);
        var list = load('pantry', rec('GET /api/pantry') || []); list.unshift(item); save('pantry', list);
        return respond(item);
      }
      case '/api/recipes/saved': {
        if (!b.name || !b.content) return respond({ error: 'name and content required' }, 400);
        var s = load('saved', rec('GET /api/recipes/saved') || []);
        var id = newId();
        s.unshift({ id: id, name: b.name, content: b.content, source: b.source || 'ai_coach',
          created_at: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }) });
        save('saved', s);
        return respond({ success: true, id: id });
      }
      case '/api/water/log': {
        var w = load('water', rec('GET /api/water/today')) || { total_ml: 0, goal_ml: 2500, logs: [] };
        var amt = Math.max(1, Math.min(10000, parseInt(b.amount_ml || 250, 10) || 250));
        w.total_ml += amt;
        w.pct = Math.round(Math.min(w.total_ml / (w.goal_ml || 2500) * 100, 100) * 10) / 10;
        var wid = newId();
        w.logs = (w.logs || []).concat([{ id: wid, amount_ml: amt, created_at: new Date().toTimeString().slice(0, 5) }]);
        save('water', w);
        return respond({ success: true, id: wid, total_ml: w.total_ml, pct: w.pct });
      }
      case '/api/translate':
        return respond({ english_name: String(b.text || ''), detected_language: 'English', confidence: 'high',
          original_script: String(b.text || '') });
      case '/api/meal-plan/generate': {
        var n = parseInt(b.days || 7, 10), keys = [1, 3, 5, 7, 14], k = 7;
        keys.forEach(function (o) { if (Math.abs(o - n) < Math.abs(k - n)) k = o; });
        return slowly(respond(rec('POST /api/meal-plan/generate#' + k)));
      }
      case '/api/meal-recipe': {
        var r = rec('POST /api/meal-recipe#' + b.name);
        return slowly(respond(r || fill(rec('POST /api/meal-recipe'), { NAME: String(b.name || '') })));
      }
      case '/api/dish/calculate':
        return slowly(respond(fill(rec('POST /api/dish/calculate'), { NAME: String(b.dish_name || 'Your dish') })));
      case '/api/recipes/variations':
        return slowly(respond(fill(rec('POST /api/recipes/variations'), { NAME: String(b.recipe_name || '') })));
      case '/api/recipes/from-ingredients':
      case '/api/recipes/ayurvedic-check': {
        var ings = (Array.isArray(b.ingredients) ? b.ingredients : String(b.ingredients || '').split(','))
          .map(function (x) { return String(x).trim(); }).filter(Boolean);
        return slowly(respond(fill(rec('POST ' + p), {}, ings)));
      }
      case '/api/recipes/dosha': {
        var dk = String(b.dosha || 'tridoshic').toLowerCase();
        return slowly(respond(rec('POST /api/recipes/dosha#' + dk) || rec('POST /api/recipes/dosha#tridoshic')));
      }
      case '/api/food/log':
      case '/api/weight/log':
      case '/api/mindfulness/log':
      case '/api/profile':
        noteSaved();
        return respond({ success: true, id: newId() });
    }
    var any = rec('POST ' + p);
    if (any !== null) return slowly(respond(any));
    return respond({ success: true, id: newId() });
  }

  window.fetch = function (input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || String(input);
    var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    if (/(^|\/)api\//.test(url) && !/^https?:\/\/(?!localhost|127\.0\.0\.1)/.test(url.replace(location.origin, ''))) {
      try { return handle(method, url, init); } catch (e) { return respond({ error: String(e) }, 500); }
    }
    return realFetch ? realFetch(input, init) : Promise.reject(new Error('fetch unavailable'));
  };

  // Pages reload after saving. Say once that the sample data stays the same.
  document.addEventListener('DOMContentLoaded', function () {
    if (!ss || ss.getItem('chefdemo:saved-note') !== '1') return;
    ss.removeItem('chefdemo:saved-note');
    var t = document.createElement('div');
    t.textContent = 'Saved for this demo. The sample log stays the same, so your entry is not kept.';
    t.setAttribute('role', 'status');
    t.style.cssText = 'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:10000;background:#0f766e;color:#fff;' +
      'padding:10px 16px;border-radius:10px;font:14px system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.35)';
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 4500);
  });
})();
