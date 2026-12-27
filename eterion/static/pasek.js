'use strict';
// Pasek na dole okna: lampki RX/TX, zegar, ruch z 30 minut, ostatnio słyszana stacja, zasięg i beacon.
// Słaby komputer: raz na sekundę zmieniają się tylko napisy, które są inne; wykres rysuje się po nowej ramce lub minucie.
window.Pasek = function (app) {
  var MINUTES = 30, KINDS = ['radio', 'aprsis', 'nadane'];
  var $ = function (id) { return document.getElementById(id); };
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
    var e = $(id);
    e.classList.add('on');
    clearTimeout(lampTimers[id]);
    lampTimers[id] = setTimeout(function () { e.classList.remove('on'); }, 400);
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
      KINDS.concat(['off']).forEach(function (k) { colors[k] = style.getPropertyValue('--p-' + k).trim(); });
    }
    var g = canvas.getContext('2d'), h = canvas.height;
    g.clearRect(0, 0, canvas.width, h);
    // słupki z kresek jak na wskaźniku wysterowania, 8 pięter
    rows.forEach(function (row, x) {
      var sum = row.radio + row.aprsis + row.nadane, lit = sum ? Math.max(1, Math.round(sum / top * 8)) : 0;
      var radio = row.radio ? Math.max(1, Math.round(row.radio / sum * lit)) : 0;
      var sent = row.nadane ? Math.max(1, Math.round(row.nadane / sum * lit)) : 0;
      for (var y = 0; y < 8; y++) {
        g.fillStyle = colors[y >= lit ? 'off' : y < radio ? 'radio' : y >= lit - sent ? 'nadane' : 'aprsis'];
        g.fillRect(x * 6, h - (y + 1) * 4, 5, 3);
      }
    });
    text('p-total', 'ramki z 30 min: ' + total);
  }

  function last() {
    // radio ma pierwszeństwo: ruch z internetu przykryłby je po sekundzie
    var r = heard.radio, f = r && (!heard.aprsis || app.now() - r.ts < 600) ? r : heard.aprsis;
    if (!f) return;
    var s = app.stations()[f.name], d = s ? app.distance(s) : null;
    var parts = [f === r ? 'z radia' : 'z internetu'];
    if (d) parts.push(app.kmText(d.km));
    parts.push(app.ago(f.ts));
    text('p-call', f.name);
    text('p-info', parts.join(' · '));
    $('p-last').className = 'p-box ' + (f === r ? 'eter' : 'net');
    var arrow = $('p-arrow'), turn = d ? 'rotate(' + d.bearing + ' 16 16)' : '';
    if (arrow.getAttribute('transform') !== turn) arrow.setAttribute('transform', turn);
    arrow.style.display = d ? '' : 'none';
  }

  // najdalsza stacja odebrana dziś z eteru (bez ramek przerzuconych z internetu przez bramkę)
  function range() {
    var day = new Date(app.now() * 1000).toDateString(), config = app.config(), stations = app.stations();
    if (!config || config.lat === null) return text('p-km', '–');
    var home = config.lat + ',' + config.lon;
    if (!best || best.day !== day || best.home !== home) best = { day: day, home: home, km: 0, name: '' };
    var found = false;
    Object.keys(stations).forEach(function (n) {
      var s = stations[n];
      if (n === config.call || !s.heard.radio || s.gate) return;
      var d = app.distance(s);
      if (d && d.km > best.km) { best.km = d.km; best.name = n; found = true; }
    });
    if (found) localStorage.setItem('zasieg', JSON.stringify(best));
    text('p-km', best.km ? app.kmText(best.km) : '–');
    text('p-far', best.name);
  }

  function beacon() {
    var b = app.beacon(), config = app.config(), left = b.next ? Math.max(0, Math.round(b.next - app.now())) : null;
    text('p-left', left === null ? 'wyłączony' : Math.floor(left / 60) + ':' + two(left % 60));
    var done = left === null || !config ? 0 : Math.max(0, Math.min(1, 1 - left / (config.beacon.minutes * 60)));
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
    if (document.hidden) return;
    var d = new Date(app.now() * 1000);
    clock(d);
    text('p-version', app.version() || '–');
    beacon();
    last();
    chart();
    if (ticks++ % 5 === 0) range();
  }
  setInterval(tick, 1000);

  $('p-last').onclick = function () { var n = $('p-call').textContent; if (app.stations()[n]) app.select(n); };
  $('p-range').onclick = function () { var n = $('p-far').textContent; if (app.stations()[n]) app.select(n); };
  $('p-ramki').onclick = function () { app.openTab('frames'); };
  $('p-ver').onclick = function () { app.openAbout(); };
  $('p-beacon').onclick = function () { app.openBeacon(); };

  return {
    seed: function (frames) {  // od najnowszej
      for (var i = frames.length - 1; i >= 0; i--) add(frames[i]);
      ticks = 0;
      tick();
    },
    frame: function (f) {
      if (!add(f)) return;
      if (f.source === 'nadane') lamp('p-tx');
      else if (f.source === 'radio') lamp('p-rx');
      else lamp('p-net');
    }
  };
};
