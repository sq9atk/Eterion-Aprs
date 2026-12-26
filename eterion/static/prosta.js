'use strict';
// Prosta mapa wektorowa wbudowana w program: drogi, rzeki, jeziora, granice i nazwy miejscowości.
// Dane (mapa-prosta/*.json) są pocięte na komórki i przeliczane raz, potem kafelek to samo rysowanie linii.
var prostaLayer = (function () {
  var DIR = 'mapa-prosta/', cache = {}, index = null;
  var LIGHT = { land: '#f3f1ec', water: '#a9cfe6', country: '#8a6d9e', region: '#c3b1d0', text: '#26343a', halo: '#f3f1ec',
    road: ['#e2703a', '#e8913f', '#e5b13f', '#b9b3a4', '#ccc7bb'] };
  var DARK = { dark: true, land: '#232a2e', water: '#16405a', country: '#9b7fb0', region: '#594a68', text: '#dbe5e7', halo: '#232a2e',
    road: ['#c9713f', '#b98a3c', '#a89446', '#6d7478', '#535a5f'] };
  var ARMY = { dark: true, land: '#10160b', water: '#0c2320', country: '#c89a2e', region: '#6b5a24', text: '#d6cc9c', halo: '#10160b',
    road: ['#d79a1e', '#b9881f', '#a89a62', '#6f6a3e', '#4b4a2c'] };


  var LCD = { land: '#a6b48a', water: '#849468', country: '#1c2612', region: '#55633f', text: '#10170a', halo: '#a6b48a',
    road: ['#1c2612', '#2a361c', '#45532f', '#66754a', '#74835a'] };

  var MORO = { land: '#d3c99b', water: '#8fa49a', country: '#7a2a12', region: '#a08a5c', text: '#2b2710', halo: '#d3c99b',
    road: ['#7a2a12', '#99501f', '#6f6427', '#817a52', '#a19a70'] };

  var LAS = { dark: true, land: '#262e1f', water: '#1e3a39', country: '#98604a', region: '#5c6442', text: '#d8dcc0', halo: '#262e1f',
    road: ['#a9673d', '#99833f', '#838d55', '#626c4b', '#4c553b'] };

  var LAB = { dark: true, land: '#06130c', water: '#0a2b2c', country: '#ffb040', region: '#6a5424', text: '#a8f0b0', halo: '#06130c',
    road: ['#4fd86a', '#35a852', '#278240', '#1c6031', '#154a27'] };

  function get(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error(url);
      return r.json();
    });
  }
  // Współrzędne świata Mercatora przy zoomie 0 (0..256), żeby rysowanie było samym mnożeniem
  function project(packed, k) {
    var out = new Float64Array(packed.length), x = 0, y = 0, box = [1e9, 1e9, -1e9, -1e9];
    for (var i = 0; i < packed.length; i += 2) {
      x += packed[i];
      y += packed[i + 1];
      var sin = Math.sin(y / k * Math.PI / 180);
      var X = (x / k + 180) / 360 * 256, Y = (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * 256;
      out[i] = X;
      out[i + 1] = Y;
      if (X < box[0]) box[0] = X;
      if (Y < box[1]) box[1] = Y;
      if (X > box[2]) box[2] = X;
      if (Y > box[3]) box[3] = Y;
    }
    return { p: out, box: box };
  }
  function prepare(data, k) {
    function line(c, packed) { var f = project(packed, k); f.c = c; return f; }
    return {
      r: data.r.map(function (r) { return line(r[0], r[1]); }),
      b: data.b.map(function (b) { return line(b[0], b[1]); }),
      w: data.w.map(function (w) { return line(0, w); }),
      a: data.a.map(function (rings) {
        var parts = rings.map(function (r) { return project(r, k); });
        return { rings: parts, box: parts[0].box };
      }),
      places: data.p.map(function (p) {
        var f = project([p[0], p[1]], k);
        return { x: f.p[0], y: f.p[1], rank: p[2], name: p[3] };
      }),
      labels: {}
    };
  }
  function load(name, k) {
    if (!cache[name]) {
      cache[name] = get(DIR + name + '.json').then(function (d) { return prepare(d, k); });
      cache[name].catch(function () { delete cache[name]; });
    }
    return cache[name];
  }
  function spis() {
    if (!index) {
      index = get(DIR + 'spis.json');
      index.catch(function () { index = null; });
    }
    return index;
  }
  function cellsFor(info, z, x, y) {
    var n = Math.pow(2, z), pad = 0.1;
    function lon(tx) { return tx / n * 360 - 180; }
    function lat(ty) { return Math.atan(Math.sinh(Math.PI * (1 - 2 * ty / n))) * 180 / Math.PI; }
    var names = [];
    for (var i = Math.floor((lon(x - pad) - info.w) / info.dx); i <= Math.floor((lon(x + 1 + pad) - info.w) / info.dx); i++) {
      for (var j = Math.floor((lat(y + 1 + pad) - info.s) / info.dy); j <= Math.floor((lat(y - pad) - info.s) / info.dy); j++) {
        if (info.komorki.indexOf(i + '_' + j) >= 0) names.push(i + '_' + j);
      }
    }
    return names;
  }
  // Napisy wybierane raz na zoom: ważniejsze najpierw, bez nachodzenia na siebie
  // jak w wektor.js: stopień „Detali” to dwa przybliżenia, na minus liczone najwyżej od 14
  function eff(z, detail) { return (detail < 0 ? Math.min(z, 14) : z) + 2 * detail; }
  function labels(part, z, size, detail) {
    var key = z + ' ' + size + ' ' + detail;
    if (part.labels[key]) return part.labels[key];
    var most = eff(z, detail) < 7 ? 0 : eff(z, detail) < 11 ? 1 : 2, scale = Math.pow(2, z), taken = [], out = [];
    part.places.slice().sort(function (a, b) { return a.rank - b.rank; }).forEach(function (p) {
      if (p.rank > most) return;
      var x = p.x * scale, y = p.y * scale, half = (p.name.length * 3.6 + 4) * size;
      for (var i = 0; i < taken.length; i++) {
        if (Math.abs(taken[i][0] - x) < taken[i][2] + half && Math.abs(taken[i][1] - y) < 16 * size) return;
      }
      taken.push([x, y, half]);
      out.push(p);
    });
    return (part.labels[key] = out);
  }

  function draw(ctx, parts, z, x, y, colors, size, relief, detail) {
    var scale = Math.pow(2, z), ox = x * 256, oy = y * 256, m = 6 / scale;
    var view = [ox / scale - m, oy / scale - m, (ox + 256) / scale + m, (oy + 256) / scale + m];
    function seen(f) { return f.box[2] >= view[0] && f.box[0] <= view[2] && f.box[3] >= view[1] && f.box[1] <= view[3]; }
    function trace(p) {
      var px = p[0] * scale - ox, py = p[1] * scale - oy, last = p.length - 2;
      ctx.moveTo(px, py);
      for (var i = 2; i <= last; i += 2) {
        var nx = p[i] * scale - ox, ny = p[i + 1] * scale - oy;
        if (i < last && Math.abs(nx - px) < 1 && Math.abs(ny - py) < 1) continue;  // punkty bliżej niż piksel
        ctx.lineTo(nx, ny);
        px = nx;
        py = ny;
      }
    }
    function lines(kind, cls, color, width, dash) {
      ctx.beginPath();
      parts.forEach(function (part) {
        part[kind].forEach(function (f) { if (f.c === cls && seen(f)) trace(f.p); });
      });
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.setLineDash(dash || []);
      ctx.stroke();
    }
    ctx.fillStyle = colors.land;
    ctx.fillRect(0, 0, 256, 256);
    ctx.lineJoin = ctx.lineCap = 'round';
    function lngX(lng) { return (lng + 180) / 360 * 256 * scale - ox; }
    function latY(lat) {
      var sin = Math.sin(lat * Math.PI / 180);
      return (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * 256 * scale - oy;
    }
    relief.forEach(function (r) { if (r.img) rzezba.paint(ctx, r.img, r.name, r.info, lngX, latY, colors.dark); });
    ctx.fillStyle = colors.water;
    parts.forEach(function (part) {
      part.a.forEach(function (f) {
        if (!seen(f)) return;
        ctx.beginPath();
        f.rings.forEach(function (r) { trace(r.p); ctx.closePath(); });
        ctx.fill('evenodd');
      });
    });
    lines('w', 0, colors.water, z < 9 ? 1 : z < 13 ? 1.6 : 3);
    if (z >= 7) lines('b', 1, colors.region, 1, [5, 4]);
    lines('b', 0, colors.country, z < 8 ? 1.5 : 2.5);
    var wide = z < 7 ? 1 : z < 9 ? 1.5 : z < 11 ? 2 : z < 13 ? 3 : z < 15 ? 4.5 : 7;
    var from = [0, 0, 7, 9, 11];
    for (var c = 4; c >= 0; c--) {
      if (eff(z, detail) >= from[c]) lines('r', c, colors.road[c], c < 3 ? wide : wide * 0.7);
    }
    ctx.textAlign = 'center';
    ctx.lineWidth = 3;
    ctx.strokeStyle = colors.halo;
    ctx.fillStyle = colors.text;
    ctx.setLineDash([]);
    parts.forEach(function (part) {
      labels(part, z, size, detail).forEach(function (p) {
        var px = p.x * scale - ox, py = p.y * scale - oy;
        if (px < -90 || px > 346 || py < -12 || py > 268) return;
        ctx.font = (p.rank ? '' : 'bold ') + (p.rank ? (p.rank === 1 ? 12 : 11) : 13) * size + 'px "IBM Plex Sans", "DejaVu Sans", sans-serif';
        ctx.strokeText(p.name, px, py);
        ctx.fillText(p.name, px, py);
      });
    });
  }

  var Layer = L.GridLayer.extend({
    createTile: function (c, done) {
      var tile = document.createElement('canvas'), ratio = Math.min(2, window.devicePixelRatio || 1);
      var colors = this.options.colors, size = this.options.size, detail = this.options.detail;
      tile.width = tile.height = 256 * ratio;
      var ctx = tile.getContext('2d');
      ctx.scale(ratio, ratio);
      var n = Math.pow(2, c.z), x = ((c.x % n) + n) % n;
      spis().then(function (info) {
        var names = c.z < 9 ? ['ogolna'] : cellsFor(info, c.z, x, c.y);
        var relief = !rzezba.on() ? [] : names.map(function (name) {
          return rzezba.load(name).promise.then(function (img) { return { img: img, name: name, info: info }; });
        });
        return Promise.all([Promise.all(names.map(function (name) { return load(name, info.k); })), Promise.all(relief)]);
      }).then(function (got) {
        draw(ctx, got[0], c.z, x, c.y, colors, size, got[1], detail);
        done(null, tile);
      }).catch(function (e) { done(e, tile); });
      return tile;
    }
  });

  return function (palette, size, detail) {
    return new Layer({
      colors: { jasny: LIGHT, ciemny: DARK, wojsko: ARMY, lcd: LCD, moro: MORO, las: LAS, lab: LAB }[palette], size: size || 1, detail: detail || 0, maxZoom: 18, keepBuffer: 3, updateWhenZooming: false,
      attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://overturemaps.org">Overture Maps</a>'
    });
  };
}());
