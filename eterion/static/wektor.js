'use strict';
// Mapa wektorowa rysowana wprost na canvasie, bez Leafleta: drogi z numerami i nazwami, miejscowości i granice kraju.
// Dane z mapa-prosta, mapa-napisy i mapa-ulice (z paczki), więc działa bez internetu. Udaje ten kawałek API Leafleta,
// którego używa app.js; klasy CSS leaflet-* są tylko po to, żeby motywy wyglądały tak samo.
var wektorSilnik = (function () {
  var DIR = 'mapa-prosta/', MARGIN = 128, MINZ = 4, MAXZ = 18, DETAIL = 10, STREETS = 12;
  var COLORS = {
    jasny: { land: '#f3f1ec', border: '#8a6d9e', text: '#26343a', road: ['#e2703a', '#e8913f', '#e5b13f', '#b9b3a4', '#ccc7bb'] },
    ciemny: { dark: true, land: '#232a2e', border: '#9b7fb0', text: '#dbe5e7', road: ['#c9713f', '#b98a3c', '#a89446', '#6d7478', '#535a5f'] },
    lcd: { land: '#a6b48a', border: '#1c2612', text: '#10170a', road: ['#1c2612', '#2a361c', '#45532f', '#66754a', '#74835a'] },
    moro: { land: '#d3c99b', border: '#7a2a12', text: '#2b2710', road: ['#7a2a12', '#99501f', '#6f6427', '#817a52', '#a19a70'] },
    las: { dark: true, land: '#262e1f', border: '#98604a', text: '#d8dcc0', road: ['#a9673d', '#99833f', '#838d55', '#626c4b', '#4c553b'] },
    lab: { dark: true, land: '#06130c', border: '#ffb040', text: '#a8f0b0', road: ['#4fd86a', '#35a852', '#278240', '#1c6031', '#154a27'] },
    abc: { land: '#dcedab', border: '#e4572e', text: '#1f1d12', road: ['#d9542f', '#c07a2c', '#877a38', '#96936c', '#aeab88'] },
    wojsko: { dark: true, land: '#10160b', border: '#c89a2e', text: '#d6cc9c', road: ['#d79a1e', '#b9881f', '#a89a62', '#6f6a3e', '#4b4a2c'] }
  };

  // --- współrzędne: świat Mercatora 0..256 przy zoomie 0 ---

  function toX(lng) { return (lng + 180) / 360 * 256; }
  function toY(lat) {
    var sin = Math.sin(Math.max(-85, Math.min(85, lat)) * Math.PI / 180);
    return (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * 256;
  }
  function toLng(x) { return x / 256 * 360 - 180; }
  function toLat(y) { return Math.atan(Math.sinh(Math.PI * (1 - y / 128))) * 180 / Math.PI; }
  function latLng(a) {
    var p = a.lat === undefined ? { lat: a[0], lng: a[1] } : { lat: a.lat, lng: a.lng };
    p.wrap = function () { return latLng([p.lat, ((p.lng + 180) % 360 + 360) % 360 - 180]); };
    return p;
  }
  function bounds(s, w, n, e) {
    return {
      s: s, w: w, n: n, e: e,
      pad: function (r) {
        var h = (n - s) * r, b = (e - w) * r;
        return bounds(s - h, w - b, n + h, e + b);
      },
      contains: function (a) {
        if (a.s !== undefined) return a.s >= s && a.n <= n && a.w >= w && a.e <= e;
        var p = latLng(a);
        return p.lat >= s && p.lat <= n && p.lng >= w && p.lng <= e;
      }
    };
  }

  // --- dane ---

  var index = null, info = null, cells = {};  // spis i komórki wspólne dla każdej kolejnej mapy
  var repaint = function () {};  // odrysowanie bieżącej mapy: dane mogą dojść już po jej podmianie na nową
  function get(name) {
    return fetch(DIR + name + '.json').then(function (r) {
      if (!r.ok) throw new Error(name);
      return r.json();
    });
  }
  function project(packed, k) {
    var out = new Float64Array(packed.length), x = 0, y = 0, box = [1e9, 1e9, -1e9, -1e9];
    for (var i = 0; i < packed.length; i += 2) {
      x += packed[i];
      y += packed[i + 1];
      var X = out[i] = toX(x / k), Y = out[i + 1] = toY(y / k);
      if (X < box[0]) box[0] = X;
      if (Y < box[1]) box[1] = Y;
      if (X > box[2]) box[2] = X;
      if (Y > box[3]) box[3] = Y;
    }
    return { p: out, box: box };
  }
  // Z pliku bierzemy tylko to, co ta mapa rysuje: wody i drobne drogi od razu odpadają
  function prepare(data, k) {
    var roads = [[], [], [], [], []];
    data.r.forEach(function (r) { if (r[0] < 5) roads[r[0]].push(project(r[1], k)); });
    return {
      roads: roads,
      borders: data.b.filter(function (b) { return b[0] === 0; }).map(function (b) { return project(b[1], k); }),
      places: data.p.map(function (p) { return { x: toX(p[0] / k), y: toY(p[1] / k), rank: p[2], name: p[3] }; })
    };
  }

  // --- warstwy na mapie: znaczniki (elementy HTML) i linie (na górnym canvasie) ---

  // Miejsce chmurki przy punkcie (x, y) na mapie, dla obu silników: nad nim, a gdy tam się nie mieści,
  // pod nim, w końcu z boku; zawsze w granicach mapy. Za duży na mapę dostaje całą jej szerokość.
  window.ustawChmurke = function (node, x, y, gap, width, height) {
    node.style.maxWidth = '';
    if (node.offsetWidth > width - 8 || node.offsetHeight > height - 8) node.style.maxWidth = (width - 8) + 'px';
    var w = node.offsetWidth, h = node.offsetHeight;
    function fit(v, size, room) { return Math.max(4, Math.min(room - size - 4, v)); }
    if (y - gap - h >= 4) return [fit(x - w / 2, w, width), fit(y - gap - h, h, height)];
    if (y + gap + h <= height - 4) return [fit(x - w / 2, w, width), fit(y + gap, h, height)];
    var side = x + gap + w <= width - 4 ? x + gap : x - gap - w;
    return [fit(side, w, width), fit(y - h / 2, h, height)];
  };

  function marker(at, options) {
    var m = { point: latLng(at), node: null, map: null, tipText: null, tipOptions: null, clicks: [] };
    function node() {
      if (m.node) return m.node;
      m.node = document.createElement('div');
      m.node.addEventListener('click', function (e) {
        e.stopPropagation();
        if (m.map && !m.map.dragged) m.clicks.forEach(function (f) { f(); });
      });
      return m.node;
    }
    m.setIcon = function (icon) {
      var n = node();
      n.className = 'leaflet-marker-icon leaflet-interactive ' + icon.className;
      n.style.width = icon.iconSize[0] + 'px';
      n.style.height = icon.iconSize[1] + 'px';
      n.style.marginLeft = -icon.iconSize[0] / 2 + 'px';
      n.style.marginTop = -icon.iconSize[1] / 2 + 'px';
      n.textContent = '';
      n.appendChild(icon.html);
      return m;
    };
    if (options && options.zIndexOffset) node().style.zIndex = options.zIndexOffset;
    if (options && options.icon) m.setIcon(options.icon);
    m.getElement = node;
    m.getLatLng = function () { return m.point; };
    m.setLatLng = function (p) { m.point = latLng(p); if (m.map) m.map.place(m); return m; };
    m.bindTooltip = function (text, opts) { m.tipText = text; m.tipOptions = opts; return m; };
    m.openTooltip = function () { if (m.map && m.tipText) m.map.showTip(m); return m; };
    m.closeTooltip = function () { if (m.map) m.map.hideTip(m); return m; };
    m.on = function (type, f) { if (type === 'click') m.clicks.push(f); return m; };
    m.addTo = function (map) { map.addMarker(m); return m; };
    m.remove = function (map) { map.removeMarker(m); };
    return m;
  }

  function polyline(points, style) {
    var line = { points: points, style: {}, map: null };
    line.setStyle = function (s) {
      Object.keys(s).forEach(function (k) { line.style[k] = s[k]; });
      if (line.map) line.map.drawLines();
      return line;
    };
    line.setLatLngs = function (p) { line.points = p; if (line.map) line.map.drawLines(); return line; };
    line.getBounds = function () {
      var all = line.points.map(latLng);
      function of(f, k) { return f.apply(Math, all.map(function (p) { return p[k]; })); }
      return bounds(of(Math.min, 'lat'), of(Math.min, 'lng'), of(Math.max, 'lat'), of(Math.max, 'lng'));
    };
    line.addTo = function (map) { map.addLine(line); return line; };
    line.remove = function (map) { map.removeLine(line); };
    return line.setStyle(style || {});
  }

  // --- kontrolki ---

  function el(tag, cls, parent) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (parent) parent.appendChild(node);
    return node;
  }
  var control = {
    zoom: function (options) {
      var box = el('div', 'leaflet-control-zoom leaflet-bar leaflet-control'), api = { getContainer: function () { return box; } };
      api.addTo = function (map) {
        [['in', '+', options.zoomInTitle, 1], ['out', '−', options.zoomOutTitle, -1]].forEach(function (b) {
          var a = el('a', 'leaflet-control-zoom-' + b[0], box);
          a.href = '#';
          a.title = b[2];
          a.setAttribute('role', 'button');
          a.textContent = b[1];
          a.onclick = function (e) { e.preventDefault(); map.zoomBy(b[3]); };
        });
        map.corner.right.insertBefore(box, map.corner.right.firstChild);
        return api;
      };
      return api;
    },
    scale: function () {
      return {
        addTo: function (map) {
          var box = el('div', 'leaflet-control-scale leaflet-control');
          map.scaleLine = el('div', 'leaflet-control-scale-line', box);
          map.corner.left.appendChild(box);
          map.drawScale();
        }
      };
    }
  };

  // --- mapa ---

  function create(id) {
    var box = document.getElementById(id);
    box.className += ' leaflet-container leaflet-grab wektor';
    box.tabIndex = 0;
    box.style.position = 'relative';
    box.style.overflow = 'hidden';
    var pane = el('div', '', box);
    pane.style.cssText = 'position:absolute;left:0;top:0';
    var base = el('canvas', '', pane), over = el('canvas', '', pane), icons = el('div', '', pane);
    base.style.cssText = over.style.cssText = 'position:absolute;left:' + -MARGIN + 'px;top:' + -MARGIN + 'px';
    icons.style.cssText = 'position:absolute;left:0;top:0';
    var tip = el('div', 'leaflet-tooltip', box);
    tip.style.cssText = 'z-index:1100;display:none';
    var controls = el('div', 'leaflet-control-container', box);
    var map = {
      corner: {
        top: el('div', 'leaflet-top leaflet-right', controls),
        right: el('div', 'leaflet-bottom leaflet-right', controls),
        left: el('div', 'leaflet-bottom leaflet-left', controls)
      },
      attributionControl: { setPrefix: function () {} }, dragged: false, scaleLine: null, onBusy: null
    };
    el('div', 'leaflet-control-attribution leaflet-control', map.corner.right).textContent = '© OpenStreetMap, Overture Maps';

    var cx = toX(19.4), cy = toY(52.1), zoom = 6, width = 0, height = 0, ratio = Math.min(2, window.devicePixelRatio || 1);
    var detail = 0;  // „Detale” z listy „Aa”: o tyle przybliżeń wcześniej (albo później) pojawiają się drogi i nazwy
    var colors = COLORS.jasny, size = 1, markers = [], lines = [], events = { moveend: [], click: [] }, queued = false, loading = 0, gone = false;

    function scale() { return Math.pow(2, zoom); }
    function screen(lat, lng) {
      var s = scale();
      return [(toX(lng) - cx) * s + width / 2, (toY(lat) - cy) * s + height / 2];
    }
    function fire(type, e) { events[type].forEach(function (f) { f(e); }); }
    function measure() {
      width = box.clientWidth;
      height = box.clientHeight;
      [base, over].forEach(function (c) {
        var w = width + 2 * MARGIN, h = height + 2 * MARGIN;
        if (c.width === Math.round(w * ratio) && c.height === Math.round(h * ratio)) return;
        c.width = Math.round(w * ratio);
        c.height = Math.round(h * ratio);
        c.style.width = w + 'px';
        c.style.height = h + 'px';
      });
    }

    // Płótno jest o MARGIN większe z każdej strony, więc przeciąganie tylko je przesuwa
    function context(canvas) {
      var ctx = canvas.getContext('2d');
      ctx.setTransform(ratio, 0, 0, ratio, MARGIN * ratio, MARGIN * ratio);
      ctx.lineJoin = ctx.lineCap = 'round';
      return ctx;
    }
    function busy() { if (map.onBusy) map.onBusy(loading > 0); }
    // Napisy przy drogach (numery i nazwy ulic) w osobnych plikach, dociągane, gdy są potrzebne
    var captions = {};
    function caption(name) {
      if (captions[name]) return captions[name].data;
      var entry = captions[name] = { data: null };
      get('../mapa-napisy/' + name).then(function (d) {
        return index.then(function (info) {
          entry.data = d.n.map(function (n) {
            return { x: toX(n[0] / info.k), y: toY(n[1] / info.k), street: n[2], road: n[3], text: n[4], turn: n[5] * Math.PI / 180 };
          });
          redraw();
        });
      }).catch(function () { delete captions[name]; });
      return null;
    }
    function cell(name) {
      if (cells[name]) return cells[name].data;
      var entry = cells[name] = { data: null };
      loading++;
      busy();
      get(name).then(function (d) {
        return index.then(function (info) { entry.data = prepare(d, info.k); });
      }).then(done, function () { delete cells[name]; loading--; busy(); });
      function done() { loading--; busy(); repaint(); }
      return null;
    }
    // Przy oddaleniu jeden plik przeglądowy, z bliska komórki, które widać
    // przy „Detalach” na plus dokładne komórki wchodzą wcześniej; na minus zostają, tylko rysujemy mniej
    function nearFrom() { return DETAIL - Math.max(0, detail); }
    // Jeden stopień „Detali” to dwa przybliżenia. Na minus liczymy najwyżej od 14, żeby także z bardzo
    // bliska coś znikało (przy 16 wszystko byłoby nadal powyżej progów i kontrolka wyglądałaby na martwą)
    function eff() { return (detail < 0 ? Math.min(zoom, 14) : zoom) + 2 * detail; }
    function visible() {
      if (!index) {
        index = get('spis');
        index.then(function (i) { info = i; repaint(); }, function () { index = null; });
      }
      if (!info) return [];
      var names = [];
      if (zoom < nearFrom()) names.push('ogolna');
      else {
        var s = scale(), w = width / 2 + MARGIN, h = height / 2 + MARGIN;
        var i0 = Math.floor((toLng(cx - w / s) - info.w) / info.dx), i1 = Math.floor((toLng(cx + w / s) - info.w) / info.dx);
        var j0 = Math.floor((toLat(cy + h / s) - info.s) / info.dy), j1 = Math.floor((toLat(cy - h / s) - info.s) / info.dy);
        for (var i = i0; i <= i1; i++) {
          for (var j = j0; j <= j1; j++) if (info.komorki.indexOf(i + '_' + j) >= 0) names.push(i + '_' + j);
        }
      }
      shownCells = names;
      return names.map(cell).filter(Boolean);
    }

    // Małe ulice: osobne, drobniejsze komórki, czytane dopiero z bliska i tylko te, które widać
    var streetIndex = null, streetInfo = null, streets = {};
    function streetCells() {
      // więcej plików niż przy jednym przybliżeniu wcześniej zamuliłoby słaby komputer
      if (eff() < STREETS || zoom < STREETS - 1) return [];
      if (!streetIndex) {
        streetIndex = get('../mapa-ulice/spis');
        streetIndex.then(function (i) { streetInfo = i; redraw(); }, function () { streetIndex = null; });
      }
      if (!streetInfo) return [];
      var i = streetInfo, s = scale(), w = width / 2 + MARGIN, h = height / 2 + MARGIN, names = [];
      var i0 = Math.floor((toLng(cx - w / s) - i.w) / i.dx), i1 = Math.floor((toLng(cx + w / s) - i.w) / i.dx);
      var j0 = Math.floor((toLat(cy + h / s) - i.s) / i.dy), j1 = Math.floor((toLat(cy - h / s) - i.s) / i.dy);
      for (var x = i0; x <= i1; x++) {
        for (var y = j0; y <= j1; y++) if (i.komorki.indexOf(x + '_' + y) >= 0) names.push(x + '_' + y);
      }
      // przy długim przeglądaniu mapy pamięć nie może rosnąć bez końca
      if (Object.keys(streets).length > 60) Object.keys(streets).forEach(function (n) { if (names.indexOf(n) < 0 && streets[n].data) delete streets[n]; });
      return names.map(street).filter(Boolean);
    }
    function street(name) {
      if (streets[name]) return streets[name].data;
      var entry = streets[name] = { data: null };
      loading++;
      busy();
      get('../mapa-ulice/' + name).then(function (d) {
        entry.data = d.u.map(function (packed) { return project(packed, streetInfo.k); });
        loading--;
        busy();
        redraw();
      }).catch(function () { delete streets[name]; loading--; busy(); });
      return null;
    }

    var shownCells = [];
    function draw() {
      var ctx = context(base), s = scale(), ox = cx * s - width / 2, oy = cy * s - height / 2;
      var view = [(ox - MARGIN) / s, (oy - MARGIN) / s, (ox + width + MARGIN) / s, (oy + height + MARGIN) / s];
      var parts = visible();
      ctx.fillStyle = colors.land;
      ctx.fillRect(-MARGIN, -MARGIN, width + 2 * MARGIN, height + 2 * MARGIN);
      function trace(f) {
        if (f.box[2] < view[0] || f.box[0] > view[2] || f.box[3] < view[1] || f.box[1] > view[3]) return;
        var p = f.p, px = p[0] * s - ox, py = p[1] * s - oy, last = p.length - 2;
        ctx.moveTo(px, py);
        for (var i = 2; i <= last; i += 2) {
          var nx = p[i] * s - ox, ny = p[i + 1] * s - oy;
          if (i < last && Math.abs(nx - px) < 1.5 && Math.abs(ny - py) < 1.5) continue;  // punkty prawie w miejscu
          ctx.lineTo(nx, ny);
          px = nx;
          py = ny;
        }
      }
      // rzeźba pod drogami; obrazek rysuje się, gdy już dojdzie
      if (rzezba.on() && info) {
        var lngX = function (lng) { return toX(lng) * s - ox; }, latY = function (lat) { return toY(lat) * s - oy; };
        shownCells.forEach(function (name) {
          var r = rzezba.load(name);
          if (r.img) rzezba.paint(ctx, r.img, name, info, lngX, latY, colors.dark);
          else if (!r.waiting) { r.waiting = true; r.promise.then(redraw); }
        });
      }
      function stroke(pick, color, wide) {
        ctx.beginPath();
        parts.forEach(function (part) { pick(part).forEach(trace); });
        ctx.strokeStyle = color;
        ctx.lineWidth = wide;
        ctx.stroke();
      }
      stroke(function (p) { return p.borders; }, colors.border, zoom < 8 ? 1.5 : 2.5);
      // pod większymi drogami
      var small = streetCells();
      if (small.length) {
        ctx.beginPath();
        small.forEach(function (list) { list.forEach(trace); });
        ctx.strokeStyle = colors.road[4];
        ctx.lineWidth = zoom < 13 ? 1 : zoom < 15 ? 1.6 : 3.5;
        ctx.stroke();
      }
      var wide = zoom < 7 ? 1 : zoom < 9 ? 1.5 : zoom < 11 ? 2 : zoom < 13 ? 3 : zoom < 15 ? 4.5 : 7;
      [4, 3, 2, 1, 0].forEach(function (c) {
        if (c === 2 && eff() < 8 || c === 3 && eff() < 10 || c === 4 && eff() < 12) return;
        stroke(function (p) { return p.roads[c]; }, colors.road[c], c < 3 ? wide : wide * (c === 3 ? 0.7 : 0.55));
      });
      names(ctx, parts, s, ox, oy);
    }
    // Najpierw miejscowości, potem numery dróg, na końcu nazwy ulic; nic na nic nie nachodzi
    function names(ctx, parts, s, ox, oy) {
      var level = eff(), most = level < 8 ? 0 : level < 13 ? 1 : 2, taken = [], same = {};
      function free(x, y, half, high) {
        if (x < -MARGIN || x > width + MARGIN || y < -MARGIN || y > height + MARGIN) return false;
        for (var i = 0; i < taken.length; i++) {
          if (Math.abs(taken[i][0] - x) < taken[i][2] + half && Math.abs(taken[i][1] - y) < taken[i][3] + high) return false;
        }
        return true;
      }
      function font(px, bold) { ctx.font = (bold ? 'bold ' : '') + px * size + 'px "IBM Plex Sans", "DejaVu Sans", sans-serif'; }
      ctx.textAlign = 'center';
      ctx.textBaseline = 'alphabetic';
      ctx.lineWidth = 3;
      ctx.strokeStyle = colors.land;
      ctx.fillStyle = colors.text;
      for (var rank = 0; rank <= most; rank++) {
        font(13 - rank, !rank);
        parts.forEach(function (part) {
          part.places.forEach(function (p) {
            if (p.rank !== rank) return;
            var x = p.x * s - ox, y = p.y * s - oy, half = (p.name.length * 3.6 + 4) * size;
            if (!free(x, y, half, 9 * size)) return;
            taken.push([x, y, half, 9 * size]);
            ctx.strokeText(p.name, x, y - 5);
            ctx.fillText(p.name, x, y - 5);
            ctx.fillRect(x - 2, y - 2, 4, 4);
          });
        });
      }
      if (level < 8) return;
      var lists = (zoom < nearFrom() ? ['ogolna'] : shownCells).map(caption).filter(Boolean);
      // ten sam napis najwyżej co 260 px
      function repeated(text, x, y) {
        var at = same[text] || (same[text] = []);
        for (var i = 0; i < at.length; i++) if (Math.abs(at[i][0] - x) + Math.abs(at[i][1] - y) < 260 / (1 + Math.max(0, detail))) return true;
        at.push([x, y]);
        return false;
      }
      ctx.textBaseline = 'middle';
      font(10, true);
      ctx.lineWidth = 1.5;
      lists.forEach(function (list) {
        list.forEach(function (n) {
          if (n.street || n.road > (level < 11 ? 2 : level < 13 ? 3 : 4)) return;
          var x = n.x * s - ox, y = n.y * s - oy, half = (n.text.length * 3.3 + 4) * size, high = 8 * size;
          if (!free(x, y, half, high) || repeated(n.text, x, y)) return;
          taken.push([x, y, half, high]);
          ctx.fillStyle = colors.land;
          ctx.strokeStyle = colors.road[n.road];
          ctx.fillRect(x - half, y - high, 2 * half, 2 * high);
          ctx.strokeRect(x - half, y - high, 2 * half, 2 * high);
          ctx.fillStyle = colors.text;
          ctx.fillText(n.text, x, y);
        });
      });
      if (level < 13) return;
      font(11);
      ctx.lineWidth = 3;
      ctx.strokeStyle = colors.land;
      ctx.fillStyle = colors.text;
      lists.forEach(function (list) {
        list.forEach(function (n) {
          if (!n.street) return;
          var x = n.x * s - ox, y = n.y * s - oy, long = (n.text.length * 3 + 2) * size;
          var half = Math.abs(Math.cos(n.turn)) * long + 6, high = Math.abs(Math.sin(n.turn)) * long + 6;
          if (!free(x, y, half, high) || repeated(n.text, x, y)) return;
          taken.push([x, y, half, high]);
          ctx.save();
          ctx.translate(x, y);
          ctx.rotate(n.turn);
          ctx.strokeText(n.text, 0, 0);
          ctx.fillText(n.text, 0, 0);
          ctx.restore();
        });
      });
    }
    function redraw() {
      if (queued) return;
      queued = true;
      requestAnimationFrame(function () { queued = false; if (!gone) draw(); });
    }

    // siatka dodaje dziesiątki linii naraz, więc rysujemy je razem w następnej klatce
    var linesQueued = false;
    map.drawLines = function () {
      if (linesQueued) return;
      linesQueued = true;
      requestAnimationFrame(function () { linesQueued = false; paintLines(); });
    };
    function paintLines() {
      var ctx = context(over);
      ctx.clearRect(-MARGIN, -MARGIN, width + 2 * MARGIN, height + 2 * MARGIN);
      lines.forEach(function (line) {
        var st = line.style;
        ctx.beginPath();
        line.points.forEach(function (p, i) {
          var q = latLng(p), at = screen(q.lat, q.lng);
          ctx[i ? 'lineTo' : 'moveTo'](at[0], at[1]);
        });
        ctx.strokeStyle = st.color || '#3388ff';
        ctx.lineWidth = st.weight || 3;
        ctx.globalAlpha = st.opacity || 1;
        ctx.setLineDash(st.dashArray ? st.dashArray.split(' ').map(Number) : []);
        ctx.stroke();
      });
    }
    map.drawScale = function () {
      if (!map.scaleLine) return;
      var metres = 40075016 * Math.cos(toLat(cy) * Math.PI / 180) / (256 * scale()) * 100;  // w 100 px
      var unit = Math.pow(10, Math.floor(Math.log(metres) / Math.LN10)), d = metres / unit;
      var round = unit * (d >= 5 ? 5 : d >= 3 ? 3 : d >= 2 ? 2 : 1);
      map.scaleLine.style.width = Math.round(100 * round / metres) + 'px';
      map.scaleLine.textContent = round < 1000 ? round + ' m' : round / 1000 + ' km';
    };

    map.place = function (m) {
      var at = screen(m.point.lat, m.point.lng), n = m.getElement();
      n.style.left = Math.round(at[0]) + 'px';
      n.style.top = Math.round(at[1]) + 'px';
    };
    map.addMarker = function (m) {
      if (m.map) return;
      m.map = map;
      markers.push(m);
      icons.appendChild(m.getElement());
      map.place(m);
    };
    map.removeMarker = function (m) {
      var i = markers.indexOf(m);
      if (i < 0) return;
      map.hideTip(m);
      markers.splice(i, 1);
      icons.removeChild(m.node);
      m.map = null;
    };
    map.addLine = function (line) {
      if (line.map) return;
      line.map = map;
      lines.push(line);
      map.drawLines();
    };
    map.removeLine = function (line) {
      var i = lines.indexOf(line);
      if (i < 0) return;
      lines.splice(i, 1);
      line.map = null;
      map.drawLines();
    };
    map.removeLayer = function (layer) { layer.remove(map); };
    map.hasLayer = function (layer) { return layer.map === map; };

    var tipFor = null;
    map.showTip = function (m) {
      var text = m.tipText(), at = screen(m.point.lat, m.point.lng);
      tipFor = m;
      tip.textContent = '';
      tip.appendChild(text);
      tip.style.display = 'block';
      tip.style.left = tip.style.top = '0';  // w rogu ma pełną szerokość do zmierzenia
      var spot = window.ustawChmurke(tip, at[0], at[1], -m.tipOptions.offset[1], width, height);
      tip.style.left = Math.round(spot[0]) + 'px';
      tip.style.top = Math.round(spot[1]) + 'px';
    };
    map.hideTip = function (m) {
      if (m && m !== tipFor) return;
      tipFor = null;
      tip.style.display = 'none';
    };

    // Wszystko od nowa: po zmianie miejsca, przybliżenia, rozmiaru albo kolorów
    function update() {
      pane.style.transform = pane.style.webkitTransform = '';
      markers.forEach(map.place);
      if (tipFor) map.showTip(tipFor);  // otwarta chmurka jedzie za stacją
      paintLines();
      map.drawScale();
      redraw();
    }
    function moved(x, y, z) {
      cx = x;
      cy = Math.max(0, Math.min(256, y));
      zoom = z;
      update();
      fire('moveend');
    }
    function clamp(z) { return Math.max(MINZ, Math.min(MAXZ, Math.round(z))); }
    map.setView = function (at, z) {
      var p = latLng(at);
      moved(toX(p.lng), toY(p.lat), clamp(z === undefined ? zoom : z));
      return map;
    };
    // przybliżenie tak, żeby punkt ekranu (px, py) został na swoim miejscu
    map.zoomBy = function (step, px, py) {
      var z = clamp(zoom + step);
      if (z === zoom) return;
      var dx = px === undefined ? 0 : px - width / 2, dy = py === undefined ? 0 : py - height / 2;
      var f = 1 / scale() - 1 / Math.pow(2, z);
      moved(cx + dx * f, cy + dy * f, z);
    };
    map.fitBounds = function (b, options) {
      var pad = options && options.padding || [0, 0];
      var w = toX(b.e) - toX(b.w), h = toY(b.s) - toY(b.n);
      var z = Math.log(Math.min((width - 2 * pad[0]) / (w || 1e-9), (height - 2 * pad[1]) / (h || 1e-9))) / Math.LN2;
      moved((toX(b.w) + toX(b.e)) / 2, (toY(b.n) + toY(b.s)) / 2, clamp(Math.min(Math.floor(z), options && options.maxZoom || MAXZ)));
    };
    map.getContainer = function () { return box; };
    map.getCenter = function () { return latLng([toLat(cy), toLng(cx)]); };
    map.getZoom = function () { return zoom; };
    map.getBounds = function () {
      var s = scale(), w = width / 2 / s, h = height / 2 / s;
      return bounds(toLat(cy + h), toLng(cx - w), toLat(cy - h), toLng(cx + w));
    };
    map.invalidateSize = function () {
      var w = width, h = height;
      measure();
      if (w === width && h === height) return;
      update();
      fire('moveend');
    };
    map.setStyle = function (theme, textSize, more) {
      detail = more || 0;
      colors = COLORS[theme] || COLORS.jasny;
      size = textSize || 1;
      redraw();
    };
    map.on = function (type, f) { events[type].push(f); return map; };

    // --- mysz i dotyk (WebKit z Ubuntu 16.04 nie zna zdarzeń pointer) ---

    var drag = null, wheel = 0;
    function local(e) {
      var r = box.getBoundingClientRect();
      return [e.clientX - r.left, e.clientY - r.top];
    }
    function outside(target) { return !controls.contains(target) && !tip.contains(target); }
    function start(at, select) {
      map.dragged = false;
      drag = { from: at, to: at, box: select ? el('div', 'leaflet-zoom-box', box) : null };
    }
    function move(at) {
      var dx = at[0] - drag.from[0], dy = at[1] - drag.from[1];
      if (!map.dragged && Math.abs(dx) < 4 && Math.abs(dy) < 4) return;
      map.dragged = true;
      drag.to = at;
      tip.style.display = 'none';  // wróci po puszczeniu
      if (drag.box) {
        var st = drag.box.style;
        st.left = Math.min(at[0], drag.from[0]) + 'px';
        st.top = Math.min(at[1], drag.from[1]) + 'px';
        st.width = Math.abs(dx) + 'px';
        st.height = Math.abs(dy) + 'px';
      } else if (Math.abs(dx) > MARGIN || Math.abs(dy) > MARGIN) {
        drag.from = at;  // koniec narysowanego zapasu: rysujemy od nowego miejsca
        moved(cx - dx / scale(), cy - dy / scale(), zoom);
      } else {
        pane.style.transform = pane.style.webkitTransform = 'translate(' + dx + 'px,' + dy + 'px)';
      }
    }
    function stop() {
      var d = drag;
      drag = null;
      if (!d) return;
      var dx = d.to[0] - d.from[0], dy = d.to[1] - d.from[1], s = scale();
      if (tipFor) map.showTip(tipFor);
      if (d.box) {
        box.removeChild(d.box);
        if (Math.abs(dx) > 8 && Math.abs(dy) > 8) {
          var x = cx + ((d.from[0] + d.to[0] - width) / 2) / s, y = cy + ((d.from[1] + d.to[1] - height) / 2) / s;
          var z = Math.log(Math.min(width / Math.abs(dx), height / Math.abs(dy))) / Math.LN2;
          moved(x, y, clamp(zoom + Math.floor(z)));
        }
      } else if (map.dragged && (dx || dy)) {
        moved(cx - dx / s, cy - dy / s, zoom);
      }
    }
    function mouseMove(e) { move(local(e)); }
    function mouseUp() {
      document.removeEventListener('mousemove', mouseMove);
      document.removeEventListener('mouseup', mouseUp);
      stop();
    }
    box.addEventListener('mousedown', function (e) {
      if (e.button || !outside(e.target)) return;
      e.preventDefault();
      box.focus();
      start(local(e), e.ctrlKey || e.shiftKey);
      document.addEventListener('mousemove', mouseMove);
      document.addEventListener('mouseup', mouseUp);
    });
    box.addEventListener('click', function (e) {
      if (map.dragged || !outside(e.target)) return;
      var at = local(e), s = scale();
      fire('click', { latlng: latLng([toLat(cy + (at[1] - height / 2) / s), toLng(cx + (at[0] - width / 2) / s)]) });
    });
    box.addEventListener('dblclick', function (e) {
      if (!outside(e.target)) return;
      var at = local(e);
      map.zoomBy(1, at[0], at[1]);
    });
    function onWheel(e) {
      e.preventDefault();
      var at = local(e), delta = e.deltaY * (e.deltaMode === 1 ? 40 : 1);
      wheel += delta;
      if (Math.abs(wheel) < 40) return;
      map.zoomBy(wheel < 0 ? 1 : -1, at[0], at[1]);
      wheel = 0;
    }
    box.addEventListener('wheel', onWheel);
    var pinch = null;
    function spread(e) {
      var a = e.touches[0], b = e.touches[1];
      return Math.sqrt(Math.pow(a.clientX - b.clientX, 2) + Math.pow(a.clientY - b.clientY, 2));
    }
    box.addEventListener('touchstart', function (e) {
      if (!outside(e.target)) return;
      if (e.touches.length === 2) {
        stop();
        pinch = { from: spread(e), to: spread(e) };
        map.dragged = true;
      } else start(local(e.touches[0]));
    });
    box.addEventListener('touchmove', function (e) {
      e.preventDefault();
      if (pinch && e.touches.length === 2) pinch.to = spread(e);
      else if (drag) move(local(e.touches[0]));
    });
    function touchEnd() {
      if (pinch) map.zoomBy(Math.round(Math.log(pinch.to / pinch.from) / Math.LN2));
      pinch = null;
      stop();
    }
    box.addEventListener('touchend', touchEnd);
    box.addEventListener('touchcancel', touchEnd);
    box.addEventListener('keydown', function (e) {
      var pan = { ArrowLeft: [-80, 0], ArrowRight: [80, 0], ArrowUp: [0, -80], ArrowDown: [0, 80] }[e.key];
      if (pan) moved(cx + pan[0] / scale(), cy + pan[1] / scale(), zoom);
      else if (e.key === '+' || e.key === '=') map.zoomBy(1);
      else if (e.key === '-') map.zoomBy(-1);
      else return;
      e.preventDefault();
    });
    function resized() { map.invalidateSize(); }
    window.addEventListener('resize', resized);
    // Koniec tej mapy (zmiana na Leafleta); element strony wymienia mapa.js, razem ze zdarzeniami na nim
    map.remove = function () {
      window.removeEventListener('resize', resized);
      document.removeEventListener('mousemove', mouseMove);
      document.removeEventListener('mouseup', mouseUp);
      map.onBusy = null;
      gone = true;
    };

    repaint = redraw;
    measure();
    return map;
  }

  return {
    land: function (palette) { return (COLORS[palette] || COLORS.jasny).land; },
    map: create, marker: marker, polyline: polyline, control: control,
    divIcon: function (options) { return options; }
  };
}());
