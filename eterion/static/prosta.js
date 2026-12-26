'use strict';
// Prosta mapa wektorowa wbudowana w program: drogi, rzeki, jeziora, granice i nazwy miejscowości.
// Dane (mapa-prosta/*.json) są pocięte na komórki i przeliczane raz, potem kafelek to samo rysowanie linii.
var prostaLayer = (function () {
  var DIR = 'mapa-prosta/', cache = {}, index = null;
  var LIGHT = { land: '#f3f1ec', water: '#a9cfe6', country: '#8a6d9e', region: '#c3b1d0', text: '#26343a', halo: '#f3f1ec',
    road: ['#e2703a', '#e8913f', '#e5b13f', '#b9b3a4', '#ccc7bb'] };
  var DARK = { dark: true, land: '#232a2e', water: '#16405a', country: '#9b7fb0', region: '#594a68', text: '#dbe5e7', halo: '#232a2e',
    road: ['#c9713f', '#b98a3c', '#a89446', '#6d7478', '#535a5f'] };
  var ARMY = { dark: true, land: '#10160b', water: '#0c2320', country: '#9c9882', region: '#55523f', text: '#d6cc9c', halo: '#10160b',
    road: ['#aeaa93', '#96927d', '#a89a62', '#6f6a3e', '#4b4a2c'] };


  var LCD = { land: '#a6b48a', water: '#849468', country: '#1c2612', region: '#55633f', text: '#10170a', halo: '#a6b48a',
    road: ['#1c2612', '#2a361c', '#45532f', '#66754a', '#74835a'] };

  var LAB = { dark: true, land: '#06130c', water: '#0a2b2c', country: '#ffb040', region: '#6a5424', text: '#a8f0b0', halo: '#06130c',
    road: ['#4fd86a', '#35a852', '#278240', '#1c6031', '#154a27'] };

  // „ABC krótkofalowca”: papierowa mapa stref i prefiksów, bez pożółknięcia i światła żarówki
  var ABC = { abc: true, land: '#dcedab', water: '#f2f5f3', country: '#ec683a', region: '#a7a870', text: '#1f1d12', halo: '#f2f5f3',
    road: ['#d9542f', '#c07a2c', '#877a38', '#96936c', '#aeab88'] };
  var swiat = null;

  function get(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error(url);
      return r.json();
    });
  }
  function loadSwiat() {
    if (!swiat) {
      var fonts = document.fonts && document.fonts.load ? document.fonts.load('bold 20px "PT Sans Narrow"').catch(function () {}) : null;
      swiat = Promise.all([get('mapa-abc.json'), fonts]).then(function (got) {
        var d = got[0];
        function ring(packed) {  // setne stopnia -> świat Mercatora przy zoomie 0
          var out = new Float64Array(packed.length);
          for (var i = 0; i < packed.length; i += 2) {
            out[i] = (packed[i] / 100 + 180) / 360 * 256;
            out[i + 1] = mercY(packed[i + 1] / 100);
          }
          return out;
        }
        function at(lat, lon) { return [(lon + 180) / 360 * 256, mercY(lat)]; }
        return {
          lands: d.l.map(ring),
          zones: d.s.map(function (s) { return { n: String(s[0]), at: at(s[1], s[2]), rings: s[3].map(ring) }; }),
          prefixes: d.p.map(function (q) { return { at: at(q[0], q[1]), prefix: q[2], name: q[3] }; })
        };
      });
      swiat.catch(function () { swiat = null; });
    }
    return swiat;
  }
  function mercY(lat) {
    var sin = Math.sin(Math.max(-85, Math.min(85, lat)) * Math.PI / 180);
    return (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * 256;
  }

  // Poniżej zoomu 7 cały świat jak na mapie z książki; bliżej zostają tylko granice stref
  function drawAbc(ctx, world, z, x, y, colors, size) {
    var scale = Math.pow(2, z), ox = x * 256, oy = y * 256, far = z < 7;
    function trace(p, shift) {
      for (var i = 0; i < p.length; i += 2) {
        var px = (p[i] + shift) * scale - ox, py = p[i + 1] * scale - oy;
        if (i) ctx.lineTo(px, py); else ctx.moveTo(px, py);
      }
      ctx.closePath();
    }
    function rings(list) {
      ctx.beginPath();
      // strefy wychodzą poza 180°, więc rysowane też przesunięte o cały obwód
      list.forEach(function (p) { [-256, 0, 256].forEach(function (shift) { trace(p, shift); }); });
    }
    ctx.lineJoin = 'round';
    ctx.setLineDash([]);
    if (far) {
      ctx.fillStyle = colors.water;
      ctx.fillRect(0, 0, 256, 256);
      rings(world.lands);
      ctx.fillStyle = colors.land;
      ctx.fill();
      ctx.strokeStyle = '#4a4720';
      ctx.lineWidth = z < 4 ? 0.7 : 1.1;
      ctx.stroke();
      // siatka co 20° długości i 15° szerokości
      ctx.beginPath();
      for (var lon = -180; lon < 180; lon += 20) {
        var gx = (lon + 180) / 360 * 256 * scale - ox;
        ctx.moveTo(gx, 0);
        ctx.lineTo(gx, 256);
      }
      for (var lat = -75; lat <= 75; lat += 15) {
        var gy = mercY(lat) * scale - oy;
        ctx.moveTo(0, gy);
        ctx.lineTo(256, gy);
      }
      ctx.strokeStyle = 'rgba(70,70,60,.22)';
      ctx.lineWidth = 0.8;
      ctx.stroke();
    }
    ctx.strokeStyle = '#f4703f';
    ctx.lineWidth = far ? 1.4 : 2;
    world.zones.forEach(function (zone) { rings(zone.rings); ctx.stroke(); });
    ctx.textAlign = 'center';
    function each(list, margin, paint) {
      list.forEach(function (item) {
        var px = item.at[0] * scale - ox, py = item.at[1] * scale - oy;
        if (px > -margin * size && px < 256 + margin * size && py > -40 * size && py < 256 + 40 * size) paint(item, px, py);
      });
    }
    if (far && z >= 3) {
      each(world.prefixes, 70, function (q, px, py) {
        ctx.fillStyle = colors.text;
        ctx.font = 'bold ' + (z < 4 ? 10 : 13) * size + 'px "PT Sans Narrow", "DejaVu Sans", sans-serif';
        ctx.fillText(q.prefix, px, py);
        if (z >= 5) {
          ctx.font = 10 * size + 'px "PT Sans Narrow", "DejaVu Sans", sans-serif';
          ctx.fillText(q.name, px, py + 12 * size);
        }
      });
    }
    if (far) {
      each(world.zones, 40, function (zone, px, py) {
        ctx.font = 'bold ' + (z < 4 ? 19 : 28) * size + 'px "PT Sans Narrow", "DejaVu Sans", sans-serif';
        ctx.lineWidth = 3;
        ctx.strokeStyle = colors.water;
        // pod prefiksem, żeby się nie zasłaniały
        ctx.strokeText(zone.n, px, py - 12 * size);
        ctx.fillStyle = '#f4703f';
        ctx.fillText(zone.n, px, py - 12 * size);
      });
    }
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
  // także sąsiednie komórki, których napisy mogą wejść na ten kafelek
  function cellsFor(info, z, x, y, size) {
    var n = Math.pow(2, z), pad = 0.25 * size;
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
        // napis wychodzący poza kafelek dorysowuje też sąsiad, więc zapas rośnie z długością i wielkością liter
        var half = (p.name.length * 4.5 + 4) * size;
        if (px < -half || px > 256 + half || py < -5 * size || py > 256 + 15 * size) return;
        ctx.font = (p.rank ? '' : 'bold ') + (p.rank ? (p.rank === 1 ? 12 : 11) : 13) * size + 'px "IBM Plex Sans", "DejaVu Sans", sans-serif';
        ctx.strokeText(p.name, px, py);
        ctx.fillText(p.name, px, py);
      });
    });
  }

  var Layer = L.GridLayer.extend({
    createTile: function (c, done) {
      var tile = document.createElement('canvas'), ratio = Math.min(2, window.devicePixelRatio || 1);
      var layer = this, colors = this.options.colors, size = this.options.size, detail = this.options.detail;
      tile.width = tile.height = 256 * ratio;
      var ctx = tile.getContext('2d');
      ctx.scale(ratio, ratio);
      var n = Math.pow(2, c.z), x = ((c.x % n) + n) % n;
      if (colors.abc && c.z < 7) {
        loadSwiat().then(function (world) {
          if (layer._map) drawAbc(ctx, world, c.z, x, c.y, colors, size);
          done(null, tile);
        }).catch(function (e) { done(e, tile); });
        return tile;
      }
      spis().then(function (info) {
        var names = c.z < 9 ? ['ogolna'] : cellsFor(info, c.z, x, c.y, size);
        var relief = !rzezba.on() ? [] : names.map(function (name) {
          return rzezba.load(name).promise.then(function (img) { return { img: img, name: name, info: info }; });
        });
        return Promise.all([Promise.all(names.map(function (name) { return load(name, info.k); })), Promise.all(relief), colors.abc ? loadSwiat() : null]);
      }).then(function (got) {
        if (!layer._map) return done(null, tile);  // przy szybkim klikaniu tę mapę zastąpiła już następna
        draw(ctx, got[0], c.z, x, c.y, colors, size, got[1], detail);
        if (got[2]) drawAbc(ctx, got[2], c.z, x, c.y, colors, size);
        done(null, tile);
      }).catch(function (e) { done(e, tile); });
      return tile;
    }
  });

  return function (tone, size, detail) {
    return new Layer({
      colors: { jasna: LIGHT, ciemna: DARK, wojskowa: ARMY, lcd: LCD, oscyloskop: LAB, abc: ABC }[tone], size: size || 1, detail: detail || 0, maxZoom: 18, keepBuffer: 3, updateWhenZooming: false,
      attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://overturemaps.org">Overture Maps</a>'
    });
  };
}());
