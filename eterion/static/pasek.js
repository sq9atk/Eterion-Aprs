'use strict';
// Pasek na dole okna: lampki RX/TX, zegar, ruch z 30 minut, ostatnio słyszana stacja, zasięg i beacon.
// Słaby komputer: raz na sekundę zmieniają się tylko napisy, które są inne; wykres rysuje się po nowej ramce lub minucie.
window.Pasek = function (app) {
  var MINUTES = 30, COLORS = ['radio', 'aprsis', 'tx', 'off'];
  var $ = function (id) { return document.getElementById(id); };
  var RANGES = [{ key: 'direct', box: 'p-range', km: 'p-km', far: 'p-far' }, { key: 'digi', box: 'p-digi', km: 'p-digi-km', far: 'p-digi-far' }];
  var buckets = {}, lastId = 0, drawn = '', colors = null, theme = null;
  var heard = { radio: null, aprsis: null }, lampTimers = {}, best = null;
  try { best = JSON.parse(localStorage.getItem('zasieg')); } catch (e) { /* brak zapisu */ }

  function text(id, value) { var e = $(id); if (e.textContent !== value) e.textContent = value; }
  function two(n) { return (n < 10 ? '0' : '') + n; }

  function add(f) {
    if (!(f.id > lastId)) return false;
    lastId = f.id;
    var minute = Math.floor(f.ts / 60), b = buckets[minute] || (buckets[minute] = { radio: 0, aprsis: 0, nadane: 0 });
    b[f.source] = (b[f.source] || 0) + 1;
    var config = app.config();
    if (heard.hasOwnProperty(f.source) && (!config || f.name !== config.call)) heard[f.source] = { name: f.name, ts: f.ts };
    return true;
  }

  function lamp(id) {
    var t = Date.now(), old = lampTimers[id];
    lampTimers[id] = t + 400;  // do kiedy świeci; przy dużym ruchu pali się stale i nie wolno jej ruszać przy każdej ramce
    if (old) return;
    $(id).classList.add('on');
    setTimeout(function off() {
      var left = lampTimers[id] - Date.now();
      if (left > 0) return setTimeout(off, left);
      lampTimers[id] = 0;
      $(id).classList.remove('on');
    }, 400);
  }
  function chart() {
    var minute = Math.floor(app.now() / 60), canvas = $('p-chart'), rows = [], total = 0, top = 4, i, b;
    var look = document.documentElement.className.replace(/\b(leaflet|splitting|picking)\S*/g, '');
    for (i = minute - MINUTES + 1; i <= minute; i++) {
      b = buckets[i] || { radio: 0, aprsis: 0, nadane: 0 };
      rows.push(b);
      var sum = b.radio + b.aprsis + b.nadane;
      total += sum;
      top = Math.max(top, sum);
    }
    var key = minute + ' ' + lastId + ' ' + look;
    if (key === drawn) return;
    drawn = key;
    Object.keys(buckets).forEach(function (m) { if (m <= minute - MINUTES) delete buckets[m]; });
    if (look !== theme) {
      theme = look;
      var style = getComputedStyle($('pasek'));
      colors = {};
      COLORS.forEach(function (k) { colors[k] = style.getPropertyValue('--p-' + k).trim(); });
    }
    var g = canvas.getContext('2d'), h = canvas.height;
    g.clearRect(0, 0, canvas.width, h);
    // słupki z kresek jak na wskaźniku wysterowania, 8 pięter; nadane czerwone na górze, widoczne także w niskim słupku
    rows.forEach(function (row, x) {
      var sum = row.radio + row.aprsis + row.nadane, lit = sum ? Math.max(row.nadane && row.nadane < sum ? 2 : 1, Math.round(sum / top * 8)) : 0;
      var radio = row.radio ? Math.max(1, Math.round(row.radio / sum * lit)) : 0;
      var sent = row.nadane ? Math.max(1, Math.round(row.nadane / sum * lit)) : 0;
      for (var y = 0; y < 8; y++) {
        g.fillStyle = colors[y >= lit ? 'off' : y >= lit - sent ? 'tx' : y < radio ? 'radio' : 'aprsis'];
        g.fillRect(x * 6, h - (y + 1) * 4, 5, 3);
      }
    });
    text('p-total', Jezyk.t('ramki z 30 min') + ': ' + total);
  }

  function last() {
    // radio ma pierwszeństwo: ruch z internetu przykryłby je po sekundzie
    var r = heard.radio, f = r && (!heard.aprsis || app.now() - r.ts < 600) ? r : heard.aprsis;
    if (!f) return;
    var s = app.stations()[f.name], d = s ? app.distance(s) : null;
    var parts = [f === r ? Jezyk.t('z radia') : Jezyk.t('z internetu')];
    if (d) parts.push(app.kmText(d.km));
    parts.push(app.ago(f.ts));
    text('p-call', f.name);
    text('p-info', parts.join(' · '));
    $('p-last').className = 'p-box ' + (f === r ? 'eter' : 'net');
    var arrow = $('p-arrow'), turn = d ? 'rotate(' + d.bearing + ' 16 16)' : '';
    if (arrow.getAttribute('transform') !== turn) arrow.setAttribute('transform', turn);
    arrow.style.display = d ? '' : 'none';
  }

  // najdalsze stacje odebrane dziś z eteru, osobno bezpośrednio i przez digi
  // (bez ramek przerzuconych z internetu przez bramkę)
  function range() {
    var today = new Date(app.now() * 1000), midnight = today.setHours(0, 0, 0, 0) / 1000, day = today.toDateString(), config = app.config(), stations = app.stations();
    if (!config || config.lat === null) return RANGES.forEach(function (r) { text(r.km, '–'); text(r.far, ''); });
    var home = config.lat + ',' + config.lon;
    if (!best || !best.direct || best.day !== day || best.home !== home) {
      best = { day: day, home: home, direct: { km: 0, name: '' }, digi: { km: 0, name: '' } };
    }
    var found = false;
    Object.keys(stations).forEach(function (n) {
      var s = stations[n];
      // lista może trzymać stacje sprzed północy, a te nie są „z dziś”
      if (n === config.call || !s.heard.radio || s.gate || s.heard.radio < midnight) return;
      var d = app.distance(s), far = best[s.direct ? 'direct' : 'digi'];
      if (d && d.km > far.km) { far.km = d.km; far.name = n; found = true; }
    });
    if (found) localStorage.setItem('zasieg', JSON.stringify(best));
    RANGES.forEach(function (r) {
      var far = best[r.key];
      text(r.km, far.km ? app.kmText(far.km) : '–');
      text(r.far, far.name);
    });
  }

  function beacon() {
    var b = app.beacon(), config = app.config(), left = b.next ? Math.max(0, Math.round(b.next - app.now())) : null;
    var entry = config && config.beacons.filter(function (x) { return x.call === b.call; })[0];
    text('p-left', left === null ? Jezyk.t(b.call === '' ? 'brak' : 'wyłączony') : Math.floor(left / 60) + ':' + two(left % 60));
    var done = left === null || !entry ? 0 : Math.max(0, Math.min(1, 1 - left / (entry.minutes * 60)));
    var width = Math.round(done * 100) + '%';
    if ($('p-fill').style.width !== width) $('p-fill').style.width = width;
  }

  // duży czas z sekundami i pod nim drugi; kliknięcie zamienia lokalny (LOC) z UTC
  var utcBig = localStorage.getItem('zegar') === 'utc';
  function clock(d) {
    var loc = two(d.getHours()) + ':' + two(d.getMinutes()), utc = two(d.getUTCHours()) + ':' + two(d.getUTCMinutes());
    text('p-time', (utcBig ? utc : loc) + ':' + two(d.getSeconds()));
    text('p-other', utcBig ? loc + ' LOC' : utc + ' UTC');
  }
  $('p-clock').onclick = function () {
    utcBig = !utcBig;
    localStorage.setItem('zegar', utcBig ? 'utc' : 'loc');
    clock(new Date(app.now() * 1000));
  };

  var ticks = 0;
  function tick() {
    if (document.hidden || document.documentElement.classList.contains('bez-paska')) return;  // schowany nie liczy niczego
    var d = new Date(app.now() * 1000);
    clock(d);
    text('p-version', app.version() || '–');
    text('p-build', app.build() ? Jezyk.t('kompilacja') + ' ' + app.build() : '');  // starszy serwer jej nie podaje
    beacon();
    last();
    chart();
    if (ticks++ % 5 === 0) range();
  }
  setInterval(tick, 1000);

  $('p-last').onclick = function () { var n = $('p-call').textContent; if (app.stations()[n]) app.select(n); };
  RANGES.forEach(function (r) {
    $(r.box).onclick = function () { var n = $(r.far).textContent; if (app.stations()[n]) app.select(n); };
  });
  $('p-ramki').onclick = function () { app.openTab('frames'); };
  $('p-ver').onclick = function () { app.openAbout(); };
  $('p-beacon').onclick = function () { app.openBeacon(); };

  return {
    seed: function (frames) {  // od najnowszej
      for (var i = frames.length - 1; i >= 0; i--) add(frames[i]);
      ticks = 0;
      tick();
    },
    cleared: function () { lastId = 0; },  // pusta baza numeruje ramki od nowa
    frame: function (f) {
      if (!add(f)) return;
      if (f.source === 'nadane') lamp('p-tx');
      else if (f.source === 'radio') lamp('p-rx');
      else lamp('p-net');
    }
  };
};
