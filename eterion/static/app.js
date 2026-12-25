'use strict';
(function () {
  var OLD = 3600, LIST_LIMIT = 200, KIND = { wiadomosc: 'depesza' };
  var SOURCE = { radio: 'Odebrana z eteru', aprsis: 'Odebrana z internetu', nadane: 'Nadana przez ten program' };
  var framesBusy = false, framesEnd = false, framesError = '', framesUnseen = 0, framesNext = null, framesAsk = 0, hiddenKinds = {};
  var $ = function (id) { return document.getElementById(id); };
  var stations = {}, markers = {}, tracks = {}, frames = [], config = null, mapState = {}, clockShift = 0;
  var selected = null, stationFrom = 'stations', tab = 'stations', baseLayer = null, baseKey = '', ownMarker = null, picking = false, area = null;
  var tilesTimer = 0;
  var remote = null, remoteMe = null, shownRemote = null, following = false, followed = '', toldView = '', viewTimer = 0, mode = 'normalny';
  var chats = {}, chatPeer = null, chatRows = [], beaconState = {}, version = null, bulletins = [];
  var STATE = { czeka: 'czeka na nadanie', przekazano: 'w Direwolfie', nadano: 'nadano', potwierdzono: 'potwierdzono', odrzucono: 'odrzucono', brak: 'brak odpowiedzi', anulowano: 'anulowano', bez_odpowiedzi: 'nadano w całości, bez czekania na odpowiedź',
    wyslano: 'nadano do siebie', wrocilo: 'wróciła z eteru', bez_nadawania: 'do siebie, bez nadawania',
    zapowiedz: 'czekam na odpowiedź rozmówcy', wysylanie: 'wysyłam', odbieranie: 'odbieram', niepelny: 'niepełny' };
  var dirty = { map: {}, list: false, frames: false }, scheduled = false;

  // --- pomocnicze ---

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function now() { return Date.now() / 1000 + clockShift; }
  function ago(ts) {
    var s = Math.max(0, now() - ts);
    if (s < 60) return 'przed chwilą';
    if (s < 3600) return Math.floor(s / 60) + ' min temu';
    if (s < 86400) return Math.floor(s / 3600) + ' godz. temu';
    return Math.floor(s / 86400) + ' d temu';
  }
  function clock(ts) {
    var d = new Date(ts * 1000);
    return d.toLocaleTimeString('pl-PL');
  }
  var pending = 0, busyTimer = 0;
  function spin(text) {
    var p = el('p', 'empty');
    p.appendChild(el('i', 'spin'));
    p.appendChild(document.createTextNode(' ' + text));
    return p;
  }
  function stamp(ts) {
    var d = new Date(ts * 1000);
    return (d.toDateString() === new Date(now() * 1000).toDateString() ? '' : ('0' + d.getDate()).slice(-2) + '.' + ('0' + (d.getMonth() + 1)).slice(-2) + ' ') + clock(ts);
  }
  function api(path, data) {
    var options = data === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
    };
    // Kręciołek dopiero po chwili, żeby nie migał przy szybkich odpowiedziach
    if (!pending++) busyTimer = setTimeout(function () { document.body.classList.add('busy'); }, 120);
    function done() {
      if (--pending) return;
      clearTimeout(busyTimer);
      document.body.classList.remove('busy');
    }
    var answer = fetch(path, options).then(function (r) {
      return r.json().then(function (body) {
        if (!r.ok) throw new Error(body.error);
        return body;
      });
    });
    answer.then(done, done);
    return answer;
  }
  function symbol(code) {
    var box = el('span', 'sym'), table = (code || '//')[0], sym = (code || '//')[1] || '/';
    function part(sheet, ch) {
      var n = ch.charCodeAt(0) - 33, u = el('u', 's' + sheet);
      if (n < 0 || n > 93) return;
      u.style.backgroundPosition = -(n % 16) * 24 + 'px ' + -Math.floor(n / 16) * 24 + 'px';
      box.appendChild(u);
    }
    part(table === '/' ? 0 : 1, sym);
    if (table !== '/' && table !== '\\') part(2, table);
    return box;
  }
  function distance(s) {
    if (!config || config.lat === null || s.lat === undefined) return null;
    var r = Math.PI / 180, a = config.lat * r, b = s.lat * r, d = (s.lon - config.lon) * r;
    var h = Math.pow(Math.sin((b - a) / 2), 2) + Math.cos(a) * Math.cos(b) * Math.pow(Math.sin(d / 2), 2);
    var bearing = Math.atan2(Math.sin(d) * Math.cos(b), Math.cos(a) * Math.sin(b) - Math.sin(a) * Math.cos(b) * Math.cos(d)) / r;
    return { km: 12742 * Math.asin(Math.min(1, Math.sqrt(h))), bearing: Math.round((bearing + 360) % 360) };
  }
  function kmText(km) { return (km < 10 ? km.toFixed(1).replace('.', ',') : Math.round(km)) + ' km'; }
  function weatherText(w) {
    var out = [];
    function add(key, unit, label) { if (w[key] !== undefined) out.push((label || '') + String(w[key]).replace('.', ',') + ' ' + unit); }
    add('temperature', '°C'); add('humidity', '%', 'wilg. '); add('pressure', 'hPa');
    add('wind_speed', 'm/s', 'wiatr ' + (w.wind_direction !== undefined ? w.wind_direction + '° ' : '')); add('wind_gust', 'm/s', 'porywy '); add('rain_1h', 'mm/h', 'deszcz ');
    return out.join(', ');
  }
  var COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function num(v) { return String(v).replace('.', ','); }
  // pełny raport do zakładki pogody: temperatura osobno, reszta w wierszach
  function weatherLines(w) {
    var air = [], wind = [], rain = [];
    if (w.humidity !== undefined) air.push('wilgotność ' + w.humidity + ' %');
    if (w.pressure !== undefined) air.push('ciśnienie ' + num(w.pressure) + ' hPa');
    if (w.wind_speed !== undefined) wind.push('wiatr ' + num(w.wind_speed) + ' m/s' +
      (w.wind_speed && w.wind_direction !== undefined ? ' z ' + COMPASS[Math.round(w.wind_direction / 45) % 8] + ' (' + w.wind_direction + '°)' : ''));
    if (w.wind_gust !== undefined) wind.push('porywy ' + num(w.wind_gust) + ' m/s');
    if (w.rain_1h !== undefined) rain.push(num(w.rain_1h) + ' mm przez godzinę');
    if (w.rain_24h !== undefined) rain.push(num(w.rain_24h) + ' mm przez dobę');
    if (w.rain_since_midnight !== undefined) rain.push(num(w.rain_since_midnight) + ' mm od północy');
    return [air.join(', '), wind.join(', '), rain.length ? 'deszcz: ' + rain.join(', ') : ''].filter(Boolean);
  }
  // nazwy, jednostki i przeliczniki przychodzą osobnymi ramkami; bez nich pokazujemy surowe liczby
  function telemetryLines(s) {
    var t = s.telemetry, def = s.tdef || {}, names = def.PARM || [], units = def.UNIT || [], lines = [];
    t.vals.forEach(function (v, i) {
      if (v === null) return;
      var e = def.EQNS && def.EQNS[i];
      if (e) v = e[0] * v * v + e[1] * v + e[2];
      lines.push((names[i] || 'Kanał ' + (i + 1)) + ': ' + num(Math.round(v * 1000) / 1000) + (units[i] ? ' ' + units[i] : ''));
    });
    if (t.bits) {
      var named = [];
      for (var i = 0; i < 8; i++) {
        if (!names[5 + i]) continue;
        var on = t.bits.charAt(i) === (def.BITS ? def.BITS.charAt(i) : '1');
        named.push(names[5 + i] + ': ' + (on ? units[5 + i] || 'wł.' : 'wył.'));
      }
      lines.push(named.length ? named.join(', ') : 'bity: ' + t.bits);
    }
    return lines;
  }
  function motionText(s) {
    if (!s.speed) return '';
    return s.speed + ' km/h' + (s.course ? ', kurs ' + s.course + '°' : '');
  }
  function isRadio(s) { return !!s.heard.radio; }
  function shown(s) {
    return (isRadio(s) && $('show-radio').checked) || (!!s.heard.aprsis && $('show-aprsis').checked);
  }
  function howHeard(s) {
    if (!isRadio(s)) return 'z internetu';
    if (s.gate) return 'przez bramkę ' + s.gate;
    return s.direct ? 'z radia, bezpośrednio' : 'z radia, przez przekaźnik';
  }

  // --- powiększenie: osobno tekst i osobno reszta interfejsu, pamiętane na tym komputerze ---

  // Powiększanie: każda rzecz osobno. Lista rozwija się z przycisku „Aa” na pasku statusu.
  // klucz, nazwa, co obejmuje; „od” to kontrolka, z której brała wielkość, zanim dostała własną
  var SCALE_GROUPS = [
    ['Okno', [['t', 'Tekst', 'litery w panelu'], ['u', 'Elementy', 'przyciski i ikony'], ['s', 'Odstępy', 'marginesy'],
      ['g', 'Górna belka', '', 't'], ['b', 'Pasek statusu', '', 't'], ['w', 'Depesze', 'czat i rozmowy', 't'], ['k', 'Monitor', 'dziennik Direwolfa', 't']]],
    ['Mapa', [['a', 'Ikony stacji', '', 'm'], ['c', 'Znaki', 'przy ikonach', 'a'], ['h', 'Chmurki', 'po kliknięciu stacji', 'a'],
      ['l', 'Ślady', 'linie i kropki trasy', 'a'], ['n', 'Nazwy', 'miejscowości i ulice', 'm'], ['p', 'Przyciski', 'na mapie', 'u'], ['d', 'Detale', 'więcej lub mniej dróg i nazw']]]];
  var SIZES = [0.7, 0.8, 0.9, 1, 1.15, 1.3, 1.5, 1.75, 2], SPACES = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  var scales = {}, SCALES = {}, FROM = {};
  function usual(k) { return k === 'd' ? 0 : 1; }  // „Detale” to nie procent, tylko ile więcej albo mniej
  SCALE_GROUPS.forEach(function (group) {
    group[1].forEach(function (row) {
      scales[row[0]] = usual(row[0]);
      SCALES[row[0]] = row[0] === 'd' ? [-2, -1, 0, 1, 2] : row[0] === 's' ? SPACES : row[0] === 'u' ? SIZES.slice(1) : row[0] === 'g' ? [0.55, 0.6].concat(SIZES) : SIZES;
      if (row[3]) FROM[row[0]] = row[3];
    });
  });
  var TEXT = 1.3;  // tyle razy większy od projektowego jest tekst przy „100%” w kontrolce
  function textSize() { return scales.t * TEXT; }
  function mapSize() { return scales.n * TEXT; }  // nazwy samej mapy
  function applyScales() {
    var root = document.documentElement;
    function set(name, value) { root.style.setProperty(name, value); }
    set('--t', textSize());
    set('--u', scales.u);
    set('--mi', scales.a);              // ikony stacji
    set('--ct', scales.c * TEXT);       // znaki przy ikonach
    set('--du', scales.h);              // chmurki
    set('--dt', scales.h * TEXT);
    set('--lu', scales.l);              // ślady
    set('--gt', mapSize());             // siatka lokatorów
    set('--pu', scales.p);              // przyciski mapy
    set('--gu', scales.g);              // górna belka
    set('--bu', scales.b);              // pasek statusu
    set('--wt', scales.w * TEXT);       // wiadomości
    set('--kt', scales.k * TEXT);       // monitor
    // małe okno: układ sam się zwęża (klasa „ciasne”), a „Odstępy” działają dodatkowo na tym
    var tight = matchMedia('(max-width: 820px), (max-height: 540px)').matches;
    root.classList.toggle('ciasne', tight);
    root.classList.toggle('zwarte', matchMedia('(max-width: 1100px), (max-height: 650px)').matches);  // pierwszy stopień
    root.classList.toggle('mini', matchMedia('(max-width: 520px), (max-height: 420px)').matches);  // trzeci stopień
    set('--s', tight ? scales.s / 2 : scales.s);
    var m = Math.max(textSize(), scales.u);
    set('--m', m);
    // panel boczny rośnie razem z napisami, ale nie zabiera mapie więcej niż 55% okna
    set('--ms', Math.min(m, Math.max(1, innerWidth * 0.55 / 375)));
    root.classList.toggle('ostre-ikony', scales.u > 1 || scales.a > 1);  // powiększone ikony biorą dokładniejszy arkusz
  }
  // „skala-t” sprzed 0.40 liczyła się od mniejszego tekstu, więc ma nową nazwę
  function storeKey(k) { return 'skala-' + (k === 't' ? 't2' : k); }
  function savedScale(k) {  // bez własnego zapisu bierze wartość kontrolki, od której się oddzieliła
    var value = localStorage.getItem(storeKey(k));
    return value !== null || !FROM[k] ? value : savedScale(FROM[k]);
  }
  Object.keys(scales).forEach(function (k) {
    var saved = parseFloat(savedScale(k));
    if (SCALES[k].indexOf(saved) >= 0) scales[k] = saved;
  });
  applyScales();
  function iconSize() { return [24 * scales.a, 24 * scales.a]; }
  function tipOptions() { return { direction: 'top', offset: [0, -10 * scales.a] }; }

  // przy dużym powiększeniu pasek chowa mniej ważne pola, żeby przycisk „Aa” został w oknie
  function fitBar() {
    var bar = $('pasek'), boxes = ['.p-traffic', '#p-range', '.p-lamps', '.p-clock', '#p-beacon', '#p-mode', '#p-last'].map(function (q) { return bar.querySelector(q); }).filter(Boolean);
    boxes.forEach(function (b) { b.classList.remove('ciasno'); });
    for (var i = 0; i < boxes.length && bar.scrollWidth > bar.clientWidth; i++) boxes[i].classList.add('ciasno');
  }
  function placeScales() {  // okienko siedzi nad mapą: panelu obok (albo pod nią) nie zasłania, żeby było widać efekt
    var box = $('scales'), bar = $('pasek').offsetHeight, split = $('split');
    var side = document.querySelector('aside').getBoundingClientRect();
    var beside = side.left - split.offsetWidth, above = side.top - split.offsetHeight;
    var left = beside >= 185, under = !left && side.left < 1 && above >= 180;  // panel obok albo pod mapą
    var bottom = under ? innerHeight - above + 2 : bar + 2;
    box.style.width = left ? Math.min(560, beside - 4) + 'px' : '';
    box.style.bottom = bottom + 'px';
    box.style.maxHeight = (innerHeight - bottom - 4) + 'px';
    box.classList.toggle('waskie', left && beside < 270);  // wąska mapa: nazwa nad przyciskami
  }
  function openScales(open) {
    $('scales').hidden = !open;
    $('scale-open').setAttribute('aria-expanded', open);
    if (open) placeScales();
  }
  var detailsWork = true;  // „Detale” rysujemy tylko sami (mapa prosta i wektorowa), gotowych kafelków nie ruszą
  function showScales() {
    Object.keys(scales).forEach(function (k) {
      $('scale-' + k).textContent = k === 'd' ? (scales.d > 0 ? '+' : '') + scales.d : Math.round(scales[k] * 100) + '%';
      $('scale-' + k + '-less').disabled = scales[k] === SCALES[k][0];
      $('scale-' + k + '-more').disabled = scales[k] === SCALES[k][SCALES[k].length - 1];
    });
    ['d-less', 'd', 'd-more'].forEach(function (id) { if (!detailsWork) $('scale-' + id).disabled = true; });
    if (detailsWork) $('scale-d').disabled = false;
    var line = $('scale-d').parentNode;
    line.title = detailsWork ? '' : 'Ta mapa to gotowe obrazki. „Detale” działają na mapie prostej i wektorowej.';
    line.querySelector('small').textContent = detailsWork ? 'więcej lub mniej dróg i nazw' : 'tylko mapa prosta i wektorowa';
  }
  function redrawScaled() {
    applyScales();
    showScales();
    fitBar();
    placeScales();
    // znaczniki na mapie mają rozmiar wpisany przy tworzeniu, więc powstają od nowa
    closeTip();
    Object.keys(tracks).forEach(function (name) { keepDots(tracks[name], {}); });  // kółka na śladach też od nowa
    if (pathLine) pathLine.setStyle({ weight: 4 * scales.l });
    Object.keys(markers).forEach(function (name) { map.removeLayer(markers[name]); delete markers[name]; });
    map.invalidateSize({ pan: false });
    if (config) { setBase(); drawOwn(); }
    redrawAll();
    }
  function setScale(k, value) {
    if (value === undefined || value === scales[k]) return;
    scales[k] = value;
    localStorage.setItem(storeKey(k), value);
    redrawScaled();
  }
  SCALE_GROUPS.forEach(function (group) {
    var box = $('scales').appendChild(el('div', 'group', ''));
    box.appendChild(el('h3', '', group[0]));
    group[1].forEach(function (row) {
      var k = row[0], line = box.appendChild(el('div', 'line', '')), label = line.appendChild(el('span', 'name', row[1]));
      if (row[2]) label.appendChild(el('small', '', row[2]));
      function button(id, text, title, step) {
        var b = line.appendChild(el('button', step ? 'step' : 'now', text));
        b.type = 'button';
        b.id = id;
        b.title = row[1] + ': ' + title;
        b.setAttribute('aria-label', b.title);
        b.onclick = function () { setScale(k, step ? SCALES[k][SCALES[k].indexOf(scales[k]) + step] : usual(k)); };
      }
      button('scale-' + k + '-less', '−', k === 'd' ? 'mniej' : 'pomniejsz', -1);
      button('scale-' + k, '', k === 'd' ? 'wróć do zwykłych' : 'wróć do 100%', 0);
      button('scale-' + k + '-more', '+', k === 'd' ? 'więcej' : 'powiększ', 1);
    });
  });
  var reset = $('scales').appendChild(el('div', 'foot', '')).appendChild(el('button', 'all', 'Wszystko na zwykłe'));
  reset.type = 'button';
  reset.onclick = function () {
    Object.keys(scales).forEach(function (k) { scales[k] = usual(k); localStorage.setItem(storeKey(k), usual(k)); });
    redrawScaled();
  };
  window.addEventListener('resize', function () { applyScales(); fitBar(); placeScales(); });
  $('scale-open').onclick = function () { openScales($('scales').hidden); };
  // zamyka je tylko drugie kliknięcie „Aa”: można klikać w programie i patrzeć na efekt
  showScales();
  fitBar();

  // Grupa pól radio udaje jedno pole (stary WebKit na części systemów rysował listy wyboru nieczytelnie)
  function choice(f) {
    if (!f || f.tagName) return f;
    var all = Array.prototype.slice.call(f);
    function picked() { return all.filter(function (r) { return r.checked; })[0]; }
    return {
      get value() { var r = picked(); return r ? r.value : ''; },
      set value(v) { all.forEach(function (r) { r.checked = r.value === String(v); }); },
      set onchange(go) { all.forEach(function (r) { r.onchange = go; }); },
      set disabled(off) { all.forEach(function (r) { r.disabled = off; }); }
    };
  }

  // --- mapa ---

  var view = {};
  try { view = JSON.parse(localStorage.getItem('widok')) || {}; } catch (e) { /* brak zapisanego widoku */ }
  // Ctrl i przeciągnięcie zaznacza obszar do pokazania; Leaflet zna to tylko z Shiftem
  var boxDown = L.Map.BoxZoom.prototype._onMouseDown, dragDown = L.Draggable.prototype._onDown;
  L.Map.BoxZoom.prototype._onMouseDown = function (e) {
    return boxDown.call(this, { shiftKey: e.shiftKey || e.ctrlKey, which: e.which, button: e.button, clientX: e.clientX, clientY: e.clientY });
  };
  L.Draggable.prototype._onDown = function (e) {
    if (!e.ctrlKey) dragDown.call(this, e);  // z Ctrl mapa ma stać w miejscu
  };
  // Mapa wektorowa (wektor.js) nie używa Leafleta; zmiana rodzaju wymaga wczytania strony od nowa
  var vector = localStorage.getItem('mapa-silnik') === 'wektor', G = vector ? wektorSilnik : L;
  var map = G.map('map', { zoomControl: false, maxZoom: 18, minZoom: 3, preferCanvas: true, wheelPxPerZoomLevel: 120 })
    .setView([view.lat || 52.1, view.lon || 19.4], view.zoom || 6);
  // wszystkie przyciski mapy w jednym słupku: pełny ekran, +, −, moja lokalizacja
  var zoomBox = G.control.zoom({ position: 'bottomright', zoomInTitle: 'Przybliż', zoomOutTitle: 'Oddal' }).addTo(map).getContainer();
  function mapButton(title, icon, before, action) {
    var a = L.DomUtil.create('a', 'map-button');
    a.href = '#';
    a.title = title;
    a.setAttribute('role', 'button');
    a.setAttribute('aria-label', title);
    a.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="' + icon + '"/></svg>';  // stały napis
    L.DomEvent.on(a, 'click', function (e) { L.DomEvent.preventDefault(e); action(); });
    zoomBox.insertBefore(a, before);
    return a;
  }
  mapButton('Pełny ekran', 'M1.5 5.5v-4h4M10.5 1.5h4v4M14.5 10.5v4h-4M5.5 14.5h-4v-4', zoomBox.firstChild, toggleFullscreen);
  mapButton('Moja lokalizacja',
    'M8 3.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 1 0 0-9M8 .5v3M8 12.5v3M.5 8h3M12.5 8h3M8 7.2a.8.8 0 1 0 0 1.6a.8.8 0 1 0 0-1.6', null, showOwn);
  var reliefButton = mapButton('Rzeźba terenu', 'M1 13.5l4.5-8 2.8 5 2.2-3.500 4.500 6.500zM5.5 5.5l1.5 2.7', null, function () {
    localStorage.setItem('rzezba', rzezba.on() ? '0' : '');
    reliefButton.setAttribute('aria-pressed', rzezba.on());
    setBase();
  });
  reliefButton.setAttribute('aria-pressed', rzezba.on());
  G.control.scale({ imperial: false }).addTo(map);
  map.attributionControl.setPrefix(false);
  var mapTimer = 0;
  map.onBusy = function (on) {
    clearTimeout(mapTimer);
    if (on) mapTimer = setTimeout(function () { $('map-busy').hidden = false; }, 250);
    else $('map-busy').hidden = true;
  };
  map.on('moveend', function () {
    var c = map.getCenter();
    localStorage.setItem('widok', JSON.stringify({ lat: c.lat, lon: c.lng, zoom: map.getZoom() }));
    $('map').classList.toggle('far', map.getZoom() < 9);
    area = null;
    redrawAll();
    tellView();
    drawGrid();
  });
  $('map').classList.toggle('far', map.getZoom() < 9);

  // --- siatka lokatorów (QTH): kwadraty jak JO90 (bliżej dzielone na 36 części), z bliska podkwadraty JO90mg ---

  var gridLayers = [], gridDark = false, gridMode = +localStorage.getItem('siatka') || 0;  // 0 brak, 1 zwykła, 2 gęsta
  function locator(lat, lon, level) {
    var x = lon + 180, y = lat + 90, up = 'ABCDEFGHIJKLMNOPQR', low = 'abcdefghijklmnopqrstuvwx';
    var name = up.charAt(Math.floor(x / 20)) + up.charAt(Math.floor(y / 10));
    if (level > 0) name += '' + Math.floor(x % 20 / 2) + Math.floor(y % 10);
    if (level > 1) name += low.charAt(Math.floor(x % 2 * 12)) + low.charAt(Math.floor(y % 1 * 24));
    return name;
  }
  // pole 20x10°, kwadrat 2x1°, jego 1/36, podkwadrat, 1/100 podkwadratu
  var GRID_LEVELS = [[20, 10], [2, 1], [1 / 3, 1 / 6], [1 / 12, 1 / 24], [1 / 120, 1 / 240]];
  function drawGrid() {
    gridLayers.forEach(function (l) { map.removeLayer(l); });
    gridLayers = [];
    if (!gridMode) return;
    // Poziomy siatki są w sobie zagnieżdżone: przy przybliżaniu grubsze linie zostają na miejscu,
    // a między nimi dochodzą drobniejsze. Dzięki temu siatka rośnie razem z mapą i nie przeskakuje.
    var zoom = map.getZoom(), dense = gridMode === 2, perDegree = 256 * Math.pow(2, zoom) / 360;
    var finest = 0, named = 0;
    GRID_LEVELS.forEach(function (l, k) {
      if (l[0] * perDegree >= (dense ? 30 : 100)) finest = k;
      if (k < 4 && l[0] * perDegree >= 100) named = k;  // napisy: pole, kwadrat i podkwadrat, rzadziej niż linie
    });
    var b = map.getBounds().pad(0.3), inner = map.getBounds();  // zapas na przeciąganie
    var nw = b.getNorthWest ? b.getNorthWest() : { lat: b.n, lng: b.w }, se = b.getSouthEast ? b.getSouthEast() : { lat: b.s, lng: b.e };
    var south = Math.max(-80, se.lat), north = Math.min(80, nw.lat), west = Math.max(-180, nw.lng), east = Math.min(180, se.lng);
    var color = gridDark ? '#a8c4d4' : '#2f5368';
    function line(points, weight, opacity) {
      gridLayers.push(G.polyline(points, { color: color, weight: weight, opacity: opacity, interactive: false }).addTo(map));
    }
    // od najdrobniejszych, żeby grubsze leżały na wierzchu
    for (var k = finest; k >= 0; k--) {
      var dx = GRID_LEVELS[k][0], dy = GRID_LEVELS[k][1], parts = k ? Math.round(GRID_LEVELS[k - 1][0] / dx) : 0;
      // dwie grubości: najdrobniejszy widoczny poziom cienko, grubsze mocniej
      var thin = k === finest && k > 0;
      var weight = dense ? (thin ? 0.7 : 2) : (thin ? 1 : 1.5), opacity = dense ? (thin ? 0.45 : 0.7) : (thin ? 0.4 : 0.55);
      var i0 = Math.ceil((west + 180) / dx), i1 = Math.floor((east + 180) / dx);
      var j0 = Math.ceil((south + 90) / dy), j1 = Math.floor((north + 90) / dy), i, j;
      if (i1 - i0 > 200 || j1 - j0 > 200) continue;
      // linie wspólne z grubszym poziomem rysuje tylko on
      for (i = i0; i <= i1; i++) if (!parts || i % parts) line([[south, i * dx - 180], [north, i * dx - 180]], weight, opacity);
      for (j = j0; j <= j1; j++) if (!parts || j % parts) line([[j * dy - 90, west], [j * dy - 90, east]], weight, opacity);
    }
    var cx = GRID_LEVELS[named][0], cy = GRID_LEVELS[named][1], level = [0, 1, 1, 2][named];
    for (var x = Math.floor((west + 180) / cx); x * cx - 180 < east; x++) {
      for (var y = Math.floor((south + 90) / cy); y * cy - 90 < north; y++) {
        var at = [y * cy - 90, x * cx - 180];  // lewy dolny róg kratki
        if (!inner.contains([at[0] + cy / 4, at[1] + cx / 4])) continue;
        var text = el('div');
        text.appendChild(el('span', gridDark ? 'dark' : '', locator(at[0] + cy / 2, at[1] + cx / 2, level)));
        gridLayers.push(G.marker(at, { icon: G.divIcon({ className: 'grid-label', iconSize: [0, 0], html: text }), keyboard: false, interactive: false }).addTo(map));
      }
    }
  }
  var GRID_ICONS = ['M1.5 1.5h13v13h-13zM5.8 1.5v13M10.2 1.5v13M1.5 5.8h13M1.5 10.2h13',
    'M1.5 1.5h13v13h-13zM4.8 1.5v13M8 1.5v13M11.2 1.5v13M1.5 4.8h13M1.5 8h13M1.5 11.2h13'];
  var gridButton = mapButton('Siatka lokatorów', GRID_ICONS[0], null, function () {
    gridMode = (gridMode + 1) % 3;
    localStorage.setItem('siatka', gridMode || '');
    showGridMode();
    drawGrid();
  });
  function showGridMode() {
    var title = 'Siatka lokatorów: ' + ['wyłączona', 'zwykła', 'gęsta'][gridMode];
    gridButton.title = title;
    gridButton.setAttribute('aria-label', title);
    gridButton.setAttribute('aria-pressed', gridMode > 0);
    gridButton.querySelector('path').setAttribute('d', GRID_ICONS[gridMode === 2 ? 1 : 0]);
  }
  showGridMode();

  function showOwn() {
    if (!config) return;
    if (config.lat === null) return openSettings('set-stacja');  // nie ma pozycji: tam się ją ustawia
    map.setView([config.lat, config.lon], Math.max(map.getZoom(), 13));
  }

  function toggleFullscreen() {
    // okno programu (aprs-okno) samo przełącza pełny ekran po zmianie tytułu
    if (window.aprsOkno) {
      var title = document.title;
      if (title === 'APRS-EKRAN') return;
      document.title = 'APRS-EKRAN';
      setTimeout(function () { document.title = title; }, 300);
      return;
    }
    var root = document.documentElement;
    if (document.fullscreenElement || document.webkitFullscreenElement || document.mozFullScreenElement) {
      (document.exitFullscreen || document.webkitExitFullscreen || document.mozCancelFullScreen).call(document);
    } else {
      var enter = root.requestFullscreen || root.webkitRequestFullscreen || root.mozRequestFullScreen;
      if (enter) enter.call(root);
    }
  }

  // --- podział okna: szerokość panelu, a na wąskim ekranie jego wysokość ---

  var split = $('split'), rootStyle = document.documentElement.style, splitQueued = null;
  function stacked() { return matchMedia('(orientation: portrait)').matches; }  // okno wyższe niż szersze
  function setSplit(size) {  // piksele, null przywraca podział domyślny
    var narrow = stacked(), box = split.parentNode;
    var name = narrow ? '--side-h' : '--side', full = narrow ? box.clientHeight : box.clientWidth;
    if (size === null) {
      rootStyle.removeProperty(name);
      localStorage.removeItem('podzial' + name);
    } else {
      size = Math.round(Math.max(narrow ? 120 : document.documentElement.classList.contains('ciasne') ? 220 : 280, Math.min(full - (narrow ? 100 : 200), size)));
      rootStyle.setProperty(name, size + 'px');
      localStorage.setItem('podzial' + name, size);
    }
    map.invalidateSize({ pan: false });
  }
  function sideSize() { var r = document.querySelector('aside').getBoundingClientRect(); return stacked() ? r.height : r.width; }
  ['--side', '--side-h'].forEach(function (name) {
    var size = parseInt(localStorage.getItem('podzial' + name), 10);
    if (size > 0) rootStyle.setProperty(name, size + 'px');
  });
  map.invalidateSize({ pan: false });
  // Mysz i dotyk osobno, bo WebKit z Ubuntu 16.04 nie zna zdarzeń pointer
  function splitMove(e) {
    var p = e.touches ? e.touches[0] : e, r = split.parentNode.getBoundingClientRect();
    e.preventDefault();
    if (splitQueued === null) requestAnimationFrame(function () { setSplit(splitQueued); splitQueued = null; });
    splitQueued = stacked() ? r.bottom - p.clientY - 5 : r.right - p.clientX - 3;
  }
  function splitStop() {
    document.body.classList.remove('splitting');
    ['mousemove', 'touchmove'].forEach(function (k) { document.removeEventListener(k, splitMove, { passive: false }); });
    ['mouseup', 'touchend', 'touchcancel'].forEach(function (k) { document.removeEventListener(k, splitStop); });
  }
  split.onmousedown = split.ontouchstart = function (e) {
    if (e.button) return;
    e.preventDefault();
    document.body.classList.add('splitting');
    ['mousemove', 'touchmove'].forEach(function (k) { document.addEventListener(k, splitMove, { passive: false }); });
    ['mouseup', 'touchend', 'touchcancel'].forEach(function (k) { document.addEventListener(k, splitStop); });
  };
  split.ondblclick = function () { setSplit(null); };
  split.onkeydown = function (e) {
    var step = { ArrowLeft: 20, ArrowUp: 20, ArrowRight: -20, ArrowDown: -20 }[e.key];
    if (step) { e.preventDefault(); setSplit(sideSize() + step); }
  };

  function setBase() {
    // „Dokładna” bez pobranego pliku: zamiast pustego tła mapa z paczki
    var offline = config.map === 'offline' && !!mapState.version, army = config.theme === 'wojskowy', dark = config.theme === 'ciemny' || army;
    var simple = config.map === 'prosta' || config.map === 'offline' && !offline, own = config.map === 'wektor';
    // kolory mapy mogą iść swoją drogą: wtedy ani khaki, ani filtr motywu
    var tone = config.map_tone || '';
    if (tone) { army = false; dark = tone === 'ciemna'; }
    var mid = tone === 'srednia' || !tone && config.theme === 'sredni';
    // „morska” i „LCD” to osobne palety: z kolorów mapy albo, przy „jak wygląd”, z motywu
    var sea = tone === 'morska' || !tone && config.theme === 'morski', lcd = tone === 'lcd' || !tone && config.theme === 'lcd';
    var gg = tone === 'gg' || !tone && config.theme === 'gg';  // kafelkom wystarcza ich własna jasna paleta
    var palette = army ? 'wojsko' : sea ? 'morski' : lcd ? 'lcd' : gg ? 'gg' : mid ? 'sredni' : dark ? 'ciemny' : 'jasny';
    gridDark = dark;
    detailsWork = simple || own;
    showScales();
    reliefButton.hidden = !simple && !own;  // kafelki z internetu i z pliku mają swoje tło
    if (own !== vector) {
      localStorage.setItem('mapa-silnik', own ? 'wektor' : '');
      // bez zapisu w przeglądarce przeładowanie kręciłoby się w kółko
      if ((localStorage.getItem('mapa-silnik') === 'wektor') === own) return location.reload();
    }
    // kafelki z internetu mają napisy w obrazku: powyżej 100% „Nazw” idą w dwukrotnym powiększeniu
    var big = !simple && !own && !offline && scales.n > 1;
    var key = [config.map, config.theme, offline ? mapState.version : '', simple || own || offline ? mapSize() : big, tone, rzezba.on(), simple || own ? scales.d : ''].join('|');
    // Ciemny i APRSdroid to te same okna jak w telefonie; różni je mapa (kafelki z internetu są zawsze jasne)
    document.documentElement.classList.toggle('aprsdroid', config.theme === 'ciemny' || config.theme === 'aprsdroid');
    document.documentElement.classList.toggle('mapa-ciemna', tone ? dark : config.theme === 'ciemny' && (offline || simple || own));
    document.documentElement.classList.toggle('wojsko', config.theme === 'wojskowy');
    document.documentElement.classList.toggle('sredni', config.theme === 'sredni');
    // kafelki (z internetu i z pliku) nie mają średniej palety, przygasza je filtr
    document.documentElement.classList.toggle('mapa-srednia', mid && !simple && !own);
    document.documentElement.classList.toggle('mapa-morska', sea && !simple && !own);
    document.documentElement.classList.toggle('mapa-lcd', lcd && !simple && !own);
    document.documentElement.classList.toggle('morski', config.theme === 'morski');
    document.documentElement.classList.toggle('lcd', config.theme === 'lcd');
    document.documentElement.classList.toggle('gg', config.theme === 'gg');
    localStorage.setItem('wyglad', config.theme);  // dla strony „Tryb pracy”
    document.documentElement.classList.toggle('mapa-filtr', army && !simple && !own);  // prosta mapa ma własne kolory
    document.documentElement.classList.toggle('mapa-offline', offline);  // ta jest już ciemna, nie odwracać
    // kafelki z internetu są jasne, ciemne robi z nich filtr
    document.documentElement.classList.toggle('mapa-noc', dark && !army && !simple && !own && !offline);
    drawGrid();
    showMapInfo();
    if (key === baseKey) return;
    baseKey = key;
    // warstwa zdjęta w trakcie rysowania nie zgłosi końca: jej licznik „Rysuję mapę” trzeba zatrzymać
    clearTimeout(tilesTimer);
    if (baseLayer) { baseLayer.off('loading').off('load'); map.removeLayer(baseLayer); }
    baseLayer = null;
    if (vector) return map.setStyle(palette, mapSize(), scales.d);
    if (offline) {
      baseLayer = protomapsL.leafletLayer({
        url: location.origin + '/map.pmtiles?v=' + mapState.version, flavor: dark ? 'dark' : 'light', lang: 'pl', maxDataZoom: mapState.zoom || 14,
        attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://protomaps.com">Protomaps</a>',
        updateWhenZooming: false, keepBuffer: 3
      });
      scaleLabels(baseLayer.labelRules, scales.n);
    } else if (simple) {
      baseLayer = prostaLayer(palette, mapSize(), scales.d);
    } else {
      baseLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 18, keepBuffer: 3, updateWhenZooming: false, tileSize: big ? 512 : 256, zoomOffset: big ? -1 : 0,
        attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>'
      });
    }
    $('map-busy').hidden = true;
    if (!baseLayer) return;
    baseLayer.on('loading', function () {
      clearTimeout(tilesTimer);
      tilesTimer = setTimeout(function () { $('map-busy').hidden = false; }, 250);
    });
    baseLayer.on('load', function () { clearTimeout(tilesTimer); $('map-busy').hidden = true; });
    baseLayer.addTo(map);
  }

  // mapa z pliku sama rysuje napisy: każdy krój w jej regułach powiększamy o tyle, ile mówią „Nazwy”
  function scaleLabels(rules, k) {
    var done = [];
    function walk(o) {
      if (!o || typeof o !== 'object' || done.indexOf(o) >= 0) return;
      done.push(o);
      if (o.font && typeof o.font.get === 'function' && done.indexOf(o.font) < 0) {
        var get = o.font.get;
        done.push(o.font);
        o.font.get = function () {
          return String(get.apply(this, arguments)).replace(/([\d.]+)px/, function (all, px) { return (px * k) + 'px'; });
        };
      }
      Object.keys(o).forEach(function (name) { if (name !== 'font') walk(o[name]); });
    }
    (rules || []).forEach(walk);
  }

  function gb(n) { return (n / 1e9).toFixed(2).replace('.', ',') + ' GB'; }
  function showMapInfo() {
    var m = mapState;
    var text = m.running && m.total ? m.message + ': ' + gb(m.done) + ' z ' + gb(m.total) : m.message;
    $('map-info').textContent = m.running ? text : (m.message ? m.message + '. ' : '') +
      (m.size ? 'Mapa na dysku: ' + gb(m.size) + ', z dnia ' + new Date(m.version * 1000).toLocaleDateString('pl-PL') + '.' : 'Nie ma mapy na dysku.');
    $('map-update').textContent = m.running ? 'Wstrzymaj pobieranie' : m.partial ? 'Pobieraj mapę dalej' : m.size ? 'Pobierz nowszą mapę' : 'Pobierz mapę Polski';
  }
  function setMapState(state) {
    mapState = state;
    if (config) setBase();
    if (state.running) setTimeout(function () { api('/api/map').then(setMapState, function () {}); }, 1000);
  }
  function mapStart() { api('/api/map/start', {}).then(setMapState); }
  function mapStop() { api('/api/map/stop', {}).then(setMapState); }

  // ta sama reguła na liście stacji i w chmurce: tylko stacja, która przyjmuje wiadomości
  function takesMessages(s) { return s.msg === true && s.kind !== 'obiekt' && !!config && s.name !== config.call; }
  function asks(s) { return s.kind !== 'obiekt' && !!config && s.name !== config.call; }
  function tip(s) {
    var box = el('div');
    box.appendChild(el('b', isRadio(s) ? 'radio' : 'aprsis', s.name));
    var d = distance(s), lines = [ago(s.ts) + ', ' + howHeard(s)];
    if (d) lines.push(kmText(d.km) + ' od Ciebie, azymut ' + d.bearing + '°');
    var motion = motionText(s);
    if (motion || s.altitude) lines.push([motion, s.altitude ? s.altitude + ' m n.p.m.' : ''].filter(Boolean).join(', '));
    if (s.weather) lines.push(weatherText(s.weather));
    if (s.comment) lines.push(s.comment);
    if (s.status) lines.push(s.status);
    if (s.app) lines.push('Program: ' + s.app);
    lines.forEach(function (t) { box.appendChild(el('div', '', t)); });
    if (s.path) box.appendChild(el('code', 'raw', s.path));
    if (takesMessages(s)) {
      var write = box.appendChild(el('button', 'main write-tip', 'Depesza'));
      L.DomEvent.disableClickPropagation(write);  // to nie jest kliknięcie w mapę
      write.onclick = function () { closeTip(); openChat(s.name); };
    }
    if (asks(s)) {
      var ask = box.appendChild(el('button', 'write-tip', 'Zapytaj'));
      L.DomEvent.disableClickPropagation(ask);
      ask.onclick = function () { closeTip(); zapytania.open(s.name); };
    }
    return box;
  }

  // Chmurka stacji na mapie tylko po kliknięciu (nie po najechaniu); zamyka ją klik w mapę albo Esc
  var tipped = null;
  function clickTip(m, content) {
    m.bindTooltip(content, tipOptions());
    if (!vector) m.off('mouseover').off('mouseout');  // Leaflet sam pokazuje po najechaniu
  }
  function openTip(m) {
    if (tipped && tipped !== m) tipped.closeTooltip();
    tipped = m;
    showTipped();
  }
  // Leaflet zna tylko stałą stronę, więc miejsce wyliczamy sami i podajemy mu jako przesunięcie
  function showTipped() {
    if (!tipped) return;
    tipped.openTooltip();
    if (vector || !tipped.isTooltipOpen()) return;  // wektor.js ustawia chmurkę sam
    var t = tipped.getTooltip(), node = t.getElement(), size = map.getSize();
    var at = map.latLngToContainerPoint(tipped.getLatLng()), gap = 10 * scales.a;
    var spot = window.ustawChmurke(node, at.x, at.y, gap, size.x, size.y);
    t.options.offset = L.point(Math.round(spot[0] - at.x + node.offsetWidth / 2), Math.round(spot[1] - at.y + node.offsetHeight));
    t.setLatLng(tipped.getLatLng());  // przelicza położenie bez budowania treści od nowa
  }
  function closeTip() {
    if (tipped) tipped.closeTooltip();
    tipped = null;
  }
  map.on('click', closeTip);
  if (!vector) map.on('zoomend resize', showTipped);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' || e.key === 'Esc') closeTip(); });

  function drawStation(name, fresh) {
    var s = stations[name], m = markers[name];
    if (!s || s.lat === undefined || !shown(s)) {
      if (m) { map.removeLayer(m); delete markers[name]; }
      dropTrack(name);
      return;
    }
    growTrack(s);
    if (config && config.lat !== null && name === config.call) {  // własną ikonę rysuje drawOwn
      if (m) { map.removeLayer(m); delete markers[name]; }
      return;
    }
    if (!area) area = map.getBounds().pad(0.3);
    if (!area.contains([s.lat, s.lon])) {  // ikony spoza ekranu tylko spowalniałyby mapę
      if (m) { map.removeLayer(m); delete markers[name]; }
      return;
    }
    var look = s.symbol + (isRadio(s) ? 'r' : 'n');
    if (!m) {
      m = markers[name] = G.marker([s.lat, s.lon], { keyboard: false });
      clickTip(m, function () { return tip(stations[name]); });
      m.on('click', function () { select(name); openTip(m); });
    } else if (m.getLatLng().lat !== s.lat || m.getLatLng().lng !== s.lon) {
      m.setLatLng([s.lat, s.lon]);
    }
    if (m.look !== look) {
      m.look = look;
      var html = el('div');
      html.appendChild(symbol(s.symbol));
      html.appendChild(el('span', 'call', s.name));
      m.setIcon(G.divIcon({ className: 'mark' + (isRadio(s) ? '' : ' net'), iconSize: iconSize(), html: html }));
    }
    if (!map.hasLayer(m)) m.addTo(map);
    if (tipped === m) showTipped();  // świeże dane w otwartej chmurce
    var node = m.getElement();
    node.classList.toggle('old', now() - s.ts > OLD);
    if (fresh && mayPing()) {
      m.odd = !m.odd;
      node.classList.toggle('new', m.odd);
      node.classList.toggle('again', !m.odd);
    }
  }
  var pings = [];
  function mayPing() {  // przy dużym ruchu ciągłe animacje zajęłyby cały procesor
    var t = Date.now();
    pings = pings.filter(function (p) { return t - p < 1200; });
    return pings.length < 3 && pings.push(t) > 0;
  }
  // --- ramka na mapie: fala wokół nadającej stacji, kreski po drodze ramki i do adresata ---

  var waves = 0;
  $('fale').checked = localStorage.getItem('fale') !== '0';
  $('fale').onchange = function () { localStorage.setItem('fale', this.checked ? '1' : '0'); };
  function placeOf(call) {
    if (config.lat !== null && call === config.call) return [config.lat, config.lon];
    var s = stations[call];
    return s && s.lat !== undefined ? [s.lat, s.lon] : null;
  }
  function radiate(f) {
    // najwyżej trzy naraz: przy dużym ruchu z APRS-IS animacje zajęłyby cały procesor
    if (!$('fale').checked || document.hidden || !config || waves >= 3) return;
    if (f.source === 'radio' && !$('show-radio').checked || f.source === 'aprsis' && !$('show-aprsis').checked) return;
    // nadający to nadawca z nagłówka ramki (przy obiektach i bramkach inny niż stacja z treści)
    var path = f.raw.split(':')[0].split(/[>,]/), tx = path.shift(), from = placeOf(tx);
    path.shift();  // adres docelowy to nazwa programu, nie stacja
    if (!from) return;
    var route = [from], last = -1, q = -1;
    path.forEach(function (hop, i) {
      if (hop.slice(-1) === '*') last = i;
      if (/^qA/.test(hop)) q = i;
    });
    path.slice(0, last + 1).concat(q < 0 ? [] : path.slice(q + 1, q + 2)).forEach(function (hop) {
      var at = placeOf(hop.replace('*', ''));
      if (at) route.push(at);
    });
    if (f.source === 'radio' && tx !== config.call && config.lat !== null) route.push([config.lat, config.lon]);
    var made = [], html = el('div');
    html.appendChild(el('i'));
    html.appendChild(el('i'));
    made.push(G.marker(from, { icon: G.divIcon({ className: 'wave', iconSize: [0, 0], html: html }), keyboard: false, interactive: false }).addTo(map));
    if (route.length > 1) made.push(G.polyline(route, { color: '#f2780c', weight: 3 * scales.l, opacity: 0.85, interactive: false }).addTo(map));
    var to = f.kind === 'wiadomosc' && f.to && placeOf(f.to), writer = placeOf(f.sender) || from;
    if (to) made.push(G.polyline([writer, to], { color: '#d6246e', weight: 3 * scales.l, dashArray: '6 6', interactive: false }).addTo(map));
    waves++;
    setTimeout(function () {
      waves--;
      made.forEach(function (layer) { map.removeLayer(layer); });
    }, 2200);
  }
  function growTrack(s) {
    var t = tracks[s.name], last = t && t.points[t.points.length - 1];
    if (!t) t = tracks[s.name] = { points: [], line: null };
    if (!last || last[0] !== s.lat || last[1] !== s.lon) t.points.push([s.lat, s.lon, s.ts]);
    if (t.points.length > 500) t.points.shift();
    var want = t.points.length > 1 && ($('show-tracks').checked || s.name === selected);
    if (want && !t.line) t.line = G.polyline(t.points, { interactive: false }).addTo(map);
    else if (want) t.line.setLatLngs(t.points);
    else if (t.line) { map.removeLayer(t.line); t.line = null; }
    if (t.line) t.line.setStyle(s.name === selected ? { color: '#e8590c', weight: 4 * scales.l, opacity: 1 } : { color: isRadio(s) ? '#0b7a75' : '#6a4fb3', weight: 2.5 * scales.l, opacity: .7 });
  }
  function dropTrack(name) {
    if (tracks[name] && tracks[name].line) { map.removeLayer(tracks[name].line); tracks[name].line = null; }
    if (tracks[name]) keepDots(tracks[name], {});
  }

  // --- punkty pośrednie śladów: kółka na załamaniach, po kliknięciu chmurka z godziną i prędkością ---

  var DOT_GAP = 14, DOTS_PER_TRACK = 60, DOTS_ALL = 250;  // gęściej i więcej tylko zapychałoby ekran i wyse
  function keepDots(t, wanted) {
    Object.keys(t.dots || {}).forEach(function (key) {
      if (!wanted[key]) { map.removeLayer(t.dots[key]); delete t.dots[key]; }
    });
  }
  function between(a, b) {  // kilometry
    var r = Math.PI / 180;
    var h = Math.pow(Math.sin((b[0] - a[0]) * r / 2), 2) + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.pow(Math.sin((b[1] - a[1]) * r / 2), 2);
    return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  function pointTip(name, i) {
    var t = tracks[name], p = t.points[i], before = t.points[i - 1], box = el('div');
    var s = stations[name];
    box.appendChild(el('b', s && !isRadio(s) ? 'aprsis' : 'radio', name));
    var lines = [p[2] ? stamp(p[2]) + ', ' + ago(p[2]) : ''];
    if (before) {
      var km = between(before, p), sec = p[2] - before[2];
      // prędkość wynika z dwóch pozycji; przy odstępie kilku sekund byłaby przypadkowa
      if (sec >= 5) lines.push('średnio ' + Math.round(km / sec * 3600) + ' km/h od poprzedniego punktu');
      lines.push('odcinek ' + kmText(km) + (sec > 0 ? ' w ' + (sec < 90 ? Math.round(sec) + ' s' : Math.round(sec / 60) + ' min') : ''));
    }
    var far = distance({ lat: p[0], lon: p[1] });
    if (far) lines.push(kmText(far.km) + ' od Ciebie, azymut ' + far.bearing + '°');
    lines.push('punkt ' + (i + 1) + ' z ' + t.points.length);
    lines.filter(Boolean).forEach(function (line) { box.appendChild(el('div', '', line)); });
    return box;
  }
  function addDot(name, p, color) {
    var dot = el('div');
    dot.appendChild(el('i')).style.borderColor = color;
    var m = G.marker([p[0], p[1]], { keyboard: false, zIndexOffset: vector ? 0 : -1000 });
    m.setIcon(G.divIcon({ className: 'track-dot', iconSize: [18 * scales.l, 18 * scales.l], html: dot }));
    clickTip(m, function () { return pointTip(name, Math.max(0, tracks[name].points.indexOf(p))); });
    m.on('click', function () { openTip(m); });
    return m.addTo(map);
  }
  function drawDots() {
    var scale = 256 * Math.pow(2, map.getZoom()), view = map.getBounds().pad(0.1), left = DOTS_ALL;
    function xy(p) {
      var sin = Math.sin(p[0] * Math.PI / 180);
      return [p[1] / 360 * scale, Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI) * scale];
    }
    // wybrana stacja pierwsza, żeby limit nie zabrał jej punktów
    Object.keys(tracks).sort(function (a, b) { return (b === selected) - (a === selected); }).forEach(function (name) {
      var t = tracks[name], wanted = {}, n = 0;
      if (t.line) {
        var color = t.line.style ? t.line.style.color : t.line.options.color;
        var near = xy(t.points[t.points.length - 1]);  // najnowszy punkt zasłania ikona stacji
        for (var i = t.points.length - 2; i >= 0 && n < DOTS_PER_TRACK && left > 0; i--) {
          var p = t.points[i], at = xy(p);
          if (Math.abs(at[0] - near[0]) < DOT_GAP && Math.abs(at[1] - near[1]) < DOT_GAP) continue;
          near = at;
          if (!view.contains([p[0], p[1]])) continue;
          var key = p.join() + color;
          wanted[key] = true;
          n++;
          left--;
          t.dots = t.dots || {};
          if (!t.dots[key]) t.dots[key] = addDot(name, p, color);
        }
      }
      keepDots(t, wanted);
    });
  }

  // własne ramki nie trafiają na listę stacji, więc chmurka bierze dane z ustawień
  function ownTip() {
    var box = el('div'), b = config.beacon;
    box.appendChild(el('b', 'radio', config.call || 'Moja stacja'));
    ['Twoja stacja', b.comment, config.lat.toFixed(5) + ', ' + config.lon.toFixed(5),
      b.enabled ? 'Radiolatarnia co ' + b.minutes + ' min' : 'Radiolatarnia wyłączona'].forEach(function (line) {
      if (line) box.appendChild(el('div', '', line));
    });
    return box;
  }

  function drawOwn() {
    if (ownMarker) map.removeLayer(ownMarker);
    ownMarker = null;
    if (config.lat === null) return;
    // własna stacja ma być widać zawsze, także zanim ktoś powtórzy nasz beacon
    var call = config.call, html = el('div');
    html.appendChild(symbol(config.beacon.symbol));
    html.appendChild(el('span', 'call', call));
    ownMarker = G.marker([config.lat, config.lon], {
      icon: G.divIcon({ className: 'mark', iconSize: iconSize(), html: html }), keyboard: false, zIndexOffset: 1000
    }).addTo(map);
    var own = ownMarker;
    clickTip(own, ownTip);
    own.on('click', function () { if (stations[call]) select(call); openTip(own); });
  }

  // --- panel ---

  function icon(name) {
    var ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#i-' + name);
    use.setAttributeNS('http://www.w3.org/1999/xlink', 'href', '#i-' + name);  // stary WebKit zna tylko ten zapis
    svg.appendChild(use);
    return svg;
  }

  function openTab(name) {
    // wyjście z Ustawień zwija sekcje; przeładowanie po zmianie mapy to nie wyjście
    if (tab === 'settings' && name !== 'settings') sections().forEach(function (d) { d.open = false; });
    tab = name;
    ['stations', 'station', 'weather', 'telemetry', 'spammers', 'chats', 'chat', 'bulletins', 'frames', 'console', 'blocked', 'settings'].forEach(function (t) { $('tab-' + t).hidden = t !== name; });
    document.querySelectorAll('nav button').forEach(function (b) {
      b.setAttribute('aria-selected', b.dataset.tab === name || (name === 'station' && b.dataset.tab === stationFrom) || (name === 'chat' && b.dataset.tab === 'chats'));
    });
    dirty.list = dirty.frames = true;
    schedule();
    tellView();
    if (name === 'console') readConsole(true);
    if (name === 'bulletins') {
      if (!bulletinForm.path.value && config) bulletinForm.path.value = config.path;
      bulletinPaths.close();
      drawBulletins();
    }
    if (name === 'spammers') { if (!$('spammers').firstChild) { $('spammers-empty').hidden = true; $('spammers').appendChild(spin('Liczę pakiety')); } readSpammers(); }
  }

  function via(text, name, title) {
    var tag = el('span', 'via ' + text);
    tag.appendChild(icon(name));
    tag.appendChild(document.createTextNode(text));
    tag.title = title;
    return tag;
  }

  function ageColor(seconds) {
    var f = Math.min(Math.max(seconds, 0) / 1800, 1);
    return 'rgb(' + [[255, 128], [255, 128], [232, 80]].map(function (c) { return Math.round(c[0] - (c[0] - c[1]) * f); }).join(',') + ')';
  }

  function place(ul, rows, before, used) {
    Object.keys(before).forEach(function (n) { if (before[n] !== used[n] && before[n].parentNode === ul) ul.removeChild(before[n]); });
    var next = ul.firstChild;
    rows.forEach(function (row) {
      if (row === next) next = next.nextSibling; else ul.insertBefore(row, next);
    });
    while (next) { var gone = next; next = next.nextSibling; ul.removeChild(gone); }
  }

  var stationRows = {};
  function stationRow(s) {
    var row = stationRows[s.name], d = distance(s), when = (d ? kmText(d.km) + ', ' : '') + ago(s.ts), radio = isRadio(s);
    var note = s.weather ? weatherText(s.weather) : motionText(s) || s.comment || s.status || (s.lat === undefined ? 'bez pozycji' : '');
    // eter: ostatnia ramka od samej stacji przyszła radiem; net: z internetu albo przez bramkę
    var air = radio && !s.gate, net = !!s.heard.aprsis || !!s.gate;
    var write = takesMessages(s);
    var look = [s.symbol, air, net, write].join('|');
    if (!row || row.look !== look) {
      row = el('li');
      row.look = look;
      var b = el('button');
      b.dataset.name = s.name;
      var cells = b.appendChild(el('span', 'cells'));
      cells.appendChild(symbol(s.symbol));
      var title = cells.appendChild(el('span', 'name ' + (radio ? 'radio' : 'aprsis'), s.name));
      if (air) title.appendChild(via('eter', 'radio', 'Odebrana z eteru'));
      if (net) title.appendChild(via('net', 'aprsis', s.gate ? 'Z internetu, nadana w eter przez bramkę' : 'Odebrana z internetu'));
      row.when = cells.appendChild(el('small', '', ''));
      row.note = cells.appendChild(el('small', 'note', ''));
      row.path = cells.appendChild(el('span', 'path', ''));
      row.appendChild(b);
      if (write) {
        var send = row.appendChild(el('button', 'write', 'Wyślij depeszę'));
        send.dataset.name = s.name;
      }
    }
    // jak w APRSdroidzie: znak i odległość blakną przez 30 minut, moja stacja ma zielone tło
    var color = document.documentElement.classList.contains('aprsdroid') ? ageColor(now() - s.ts) : '';
    if (row.color !== color) row.firstChild.querySelector('.name').style.color = row.when.style.color = row.color = color;
    row.classList.toggle('mine', !!config && s.name === config.call);
    if (row.whenText !== when) row.when.textContent = row.whenText = when;
    if (row.noteText !== note) row.note.textContent = row.noteText = note;
    var path = s.path + '|' + (s.gate || '') + '|' + s.direct;
    if (row.pathText !== path) {
      row.pathText = path;
      row.path.textContent = '';
      row.path.appendChild(pathBox(s.path ? s.path.split(',') : [], s.gate, s.direct));
    }
    return row;
  }

  var sortNear = localStorage.getItem('kolejnosc') === 'blisko';
  function drawList() {
    var find = $('search').value.trim().toUpperCase(), all = Object.keys(stations).map(function (k) { return stations[k]; });
    if (tab !== 'stations') return;
    var list = all.filter(function (s) { return shown(s) && (!find || s.name.toUpperCase().indexOf(find) >= 0); });
    var far = {};  // odległość liczymy raz na stację; bez pozycji trafiają na koniec
    if (sortNear) list.forEach(function (s) { var d = distance(s); far[s.name] = d ? d.km : 1e9; });
    list.sort(function (a, b) { return (far[a.name] - far[b.name]) || b.ts - a.ts; });
    // Wiersze zostają między odświeżeniami; przestawiamy i zmieniamy tylko to, co się zmieniło
    var ul = $('stations'), used = {};
    place(ul, list.slice(0, LIST_LIMIT).map(function (s) { return (used[s.name] = stationRow(s)); }), stationRows, used);
    stationRows = used;
    $('stations-empty').hidden = list.length > 0;
    $('stations-empty').textContent = all.length ? 'Żadna stacja nie pasuje.' : 'Czekam na pierwszą stację.';
  }

  var weatherRows = {};
  function weatherRow(s) {
    var row = weatherRows[s.name], w = s.weather, d = distance(s);
    var when = (d ? kmText(d.km) + ', ' : '') + ago(s.weather_ts || s.ts);
    var radio = isRadio(s), air = radio && !s.gate, net = !!s.heard.aprsis || !!s.gate;
    var look = JSON.stringify([w, s.symbol, air, net, s.comment]);
    if (!row || row.look !== look) {
      row = el('li');
      row.look = look;
      var b = row.appendChild(el('button'));
      b.dataset.name = s.name;
      var head = b.appendChild(el('span', 'head'));
      head.appendChild(symbol(s.symbol));
      var title = head.appendChild(el('span', 'name ' + (radio ? 'radio' : 'aprsis'), s.name));
      if (air) title.appendChild(via('eter', 'radio', 'Odebrana z eteru'));
      if (net) title.appendChild(via('net', 'aprsis', s.gate ? 'Z internetu, nadana w eter przez bramkę' : 'Odebrana z internetu'));
      if (w.temperature !== undefined) head.appendChild(el('b', 'temp', num(w.temperature) + ' °C'));
      row.when = b.appendChild(el('small', '', ''));
      weatherLines(w).forEach(function (line) { b.appendChild(el('span', 'values', line)); });
      if (s.comment) b.appendChild(el('small', 'note', s.comment));
    }
    if (row.whenText !== when) row.when.textContent = row.whenText = when;
    return row;
  }

  function drawWeather() {
    if (tab !== 'weather') return;
    var find = $('search').value.trim().toUpperCase();
    var all = Object.keys(stations).map(function (k) { return stations[k]; }).filter(function (s) { return !!s.weather; });
    var list = all.filter(function (s) { return !find || s.name.toUpperCase().indexOf(find) >= 0; });
    list.sort(function (a, b) { return (b.weather_ts || b.ts) - (a.weather_ts || a.ts); });
    var used = {};
    place($('weather'), list.slice(0, LIST_LIMIT).map(function (s) { return (used[s.name] = weatherRow(s)); }), weatherRows, used);
    weatherRows = used;
    $('weather-empty').hidden = list.length > 0;
    $('weather-empty').textContent = all.length ? 'Żaden raport nie pasuje.' : 'Nie odebrano jeszcze żadnego raportu pogodowego.';
  }

  var telemetryRows = {};
  function telemetryRow(s) {
    var row = telemetryRows[s.name], t = s.telemetry, d = distance(s);
    var when = (d ? kmText(d.km) + ', ' : '') + ago(s.telemetry_ts || s.ts);
    var radio = isRadio(s), air = radio && !s.gate, net = !!s.heard.aprsis || !!s.gate;
    var look = JSON.stringify([t, s.tdef, s.symbol, air, net]);
    if (!row || row.look !== look) {
      row = el('li');
      row.look = look;
      var b = row.appendChild(el('button'));
      b.dataset.name = s.name;
      var head = b.appendChild(el('span', 'head'));
      head.appendChild(symbol(s.symbol));
      var title = head.appendChild(el('span', 'name ' + (radio ? 'radio' : 'aprsis'), s.name));
      if (air) title.appendChild(via('eter', 'radio', 'Odebrana z eteru'));
      if (net) title.appendChild(via('net', 'aprsis', s.gate ? 'Z internetu, nadana w eter przez bramkę' : 'Odebrana z internetu'));
      row.when = b.appendChild(el('small', '', ''));
      if (s.tdef && s.tdef.title) b.appendChild(el('small', 'note', s.tdef.title));
      telemetryLines(s).forEach(function (line) { b.appendChild(el('span', 'values', line)); });
    }
    if (row.whenText !== when) row.when.textContent = row.whenText = when;
    return row;
  }

  function drawTelemetry() {
    if (tab !== 'telemetry') return;
    var find = $('search').value.trim().toUpperCase();
    var all = Object.keys(stations).map(function (k) { return stations[k]; }).filter(function (s) { return !!s.telemetry; });
    var list = all.filter(function (s) { return !find || s.name.toUpperCase().indexOf(find) >= 0; });
    list.sort(function (a, b) { return (b.telemetry_ts || b.ts) - (a.telemetry_ts || a.ts); });
    var used = {};
    place($('telemetry'), list.slice(0, LIST_LIMIT).map(function (s) { return (used[s.name] = telemetryRow(s)); }), telemetryRows, used);
    telemetryRows = used;
    $('telemetry-empty').hidden = list.length > 0;
    $('telemetry-empty').textContent = all.length ? 'Żaden raport nie pasuje.' : 'Nie odebrano jeszcze żadnej telemetrii.';
  }

  function drawFrames() {
    if (tab !== 'frames') return;
    // Lista bywa długa, więc dokładamy tylko nowe wiersze z góry i starsze z dołu
    var list = $('frames'), view = $('tab-frames'), top = list.firstChild, height = view.scrollHeight;
    var atTop = view.scrollTop < 40, fresh = 0;
    while (top && fresh < frames.length && frames[fresh].node !== top) fresh++;
    if (!top || fresh === frames.length) {
      list.textContent = '';
      top = null;
      fresh = 0;
      framesUnseen = 0;
    }
    if (atTop && frames.length > LIST_LIMIT) {
      frames.length = LIST_LIMIT;
      framesEnd = false;
      framesNext = frames[LIST_LIMIT - 1].id;
    }
    if (fresh) {
      list.insertBefore(frameRows(0, fresh), top);
      if (!atTop) view.scrollTop += view.scrollHeight - height;  // czytany wiersz zostaje na miejscu
    }
    while (list.childNodes.length > frames.length) list.removeChild(list.lastChild);
    list.appendChild(frameRows(list.childNodes.length, frames.length));
    framesUnseen = atTop ? 0 : framesUnseen + fresh;
    drawFramesInfo();
    moreFrames();  // przy filtrze lista może nie wypełniać okna
  }
  function frameRows(from, to) {
    var box = document.createDocumentFragment();
    for (var i = from; i < to; i++) {
      var f = frames[i];
      if (!f.node) {
        f.node = el('li', f.source);
        f.node.title = SOURCE[f.source] || '';
        var b = el('button', '', f.name);
        b.dataset.name = f.name;
        f.node.appendChild(icon(f.source));
        f.node.appendChild(b);
        f.node.appendChild(el('small', '', '  ' + stamp(f.ts) + ', ' + (KIND[kindOf(f)] || kindOf(f)) + (f.repeated ? ', powtórka' : '')));
        f.node.appendChild(framePath(f));
        if (f.app) f.node.appendChild(el('div', 'path', 'Program: ' + f.app));
        f.node.appendChild(el('code', '', f.raw));
      }
      box.appendChild(f.node);
    }
    return box;
  }
  function framePath(f) {
    return pathBox(f.raw.slice(0, f.raw.indexOf(':')).split(',').slice(1), f.gate, f.source === 'radio');
  }
  function pathBox(hops, gate, radio) {
    var used = -1, box = el('div', 'path', 'Ścieżka: ');
    hops.forEach(function (h, i) { if (h.slice(-1) === '*') used = i; });  // gwiazdka: tędy i wcześniej już przeszła
    hops.forEach(function (h, i) {
      if (i) box.appendChild(document.createTextNode(', '));
      box.appendChild(i <= used ? el('b', '', h) : document.createTextNode(h));
    });
    if (!hops.length) box.appendChild(document.createTextNode('brak'));
    if (gate) box.appendChild(document.createTextNode(' (z internetu przez bramkę ' + gate + ')'));
    else if (radio && used < 0) box.appendChild(document.createTextNode(' (usłyszana bezpośrednio)'));
    box.title = 'Pogrubione: przekaźniki, przez które ramka już przeszła';
    return box;
  }
  function drawFramesInfo() {
    $('frames-empty').hidden = frames.length > 0 || !framesEnd;
    $('frames-empty').textContent = Object.keys(hiddenKinds).length ? 'Żaden pakiet od uruchomienia nie pasuje do filtra.' : 'Nie odebrano jeszcze żadnego pakietu.';
    $('frames-new').hidden = !framesUnseen;
    $('frames-new').textContent = 'Nowe pakiety: ' + framesUnseen + ', pokaż';
    $('frames-more').hidden = !frames.length && framesEnd;
    var text = framesError || (framesEnd ? 'To pierwszy pakiet od uruchomienia. Wcześniejsze są w dzienniku w katalogu ~/.eterion/dziennik.' : '');
    if (text || !framesBusy) $('frames-more').textContent = text;  // kręciołek tylko podczas wczytywania
    else if (!$('frames-more').querySelector('.spin')) {
      $('frames-more').textContent = '';
      $('frames-more').appendChild(el('i', 'spin'));
      $('frames-more').appendChild(document.createTextNode(' Wczytuję starsze'));
    }
  }
  function moreFrames() {
    var view = $('tab-frames');
    if (tab !== 'frames' || framesBusy || framesEnd || framesNext === null || view.scrollHeight - view.scrollTop - view.clientHeight > 800) return;
    var from = framesNext, asked = ++framesAsk;
    framesBusy = true;
    drawFramesInfo();
    api('/api/frames/' + from + '?ukryte=' + Object.keys(hiddenKinds).join(',')).then(function (data) {
      if (asked !== framesAsk) return;  // w trakcie zmienił się filtr
      framesBusy = false;
      framesError = '';
      if (framesNext !== from) return;  // albo lista została skrócona
      framesEnd = data.next === null;
      framesNext = data.next;
      var known = frames.length ? frames[frames.length - 1].id : Infinity;
      frames = frames.concat(data.frames.filter(function (f) { return f.id < known; }));
      drawFrames();
    }, function () {
      if (asked !== framesAsk) return;
      framesBusy = false;
      framesError = 'Nie udało się wczytać starszych ramek. Przewiń jeszcze raz.';
      drawFramesInfo();
    });
  }
  $('tab-frames').onscroll = function () {
    if (tab !== 'frames') return;
    if (framesUnseen && this.scrollTop < 40) { framesUnseen = 0; drawFramesInfo(); }
    moreFrames();
  };
  // Filtr: ukryte źródła i rodzaje. Program pomija je też przy wczytywaniu starszych
  function kindOf(f) { return f.weather ? 'pogoda' : f.kind; }
  function frameShown(f) { return !hiddenKinds[f.source] && !hiddenKinds[kindOf(f)]; }
  function drawFilter() {
    document.querySelectorAll('[data-hide]').forEach(function (b) { b.setAttribute('aria-pressed', !hiddenKinds[b.dataset.hide]); });
    $('filter-all').hidden = !Object.keys(hiddenKinds).length;
  }
  function setFilter(hidden) {
    hiddenKinds = hidden;
    localStorage.setItem('ukryte', Object.keys(hidden).join(','));
    drawFilter();
    framesAsk++;
    frames = [];
    framesBusy = framesEnd = false;
    framesError = '';
    framesUnseen = 0;
    framesNext = 999999999999999;
    $('frames').textContent = '';
    moreFrames();
  }
  $('frame-filter').onclick = function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    var next = b.id === 'filter-all' ? {} : Object.assign({}, hiddenKinds);
    if (b.dataset.hide) { if (next[b.dataset.hide]) delete next[b.dataset.hide]; else next[b.dataset.hide] = 1; }
    setFilter(next);
  };
  (localStorage.getItem('ukryte') || '').split(',').forEach(function (k) { if (k) hiddenKinds[k] = 1; });
  drawFilter();
  $('frames-new').onclick = function () { $('tab-frames').scrollTop = 0; };

  function select(name, pan) {
    var before = selected;
    selected = name;
    if (tab !== 'station') stationFrom = tab === 'weather' || tab === 'telemetry' || tab === 'spammers' ? tab : 'stations';
    [before, name].forEach(function (n) { if (n && stations[n]) dirty.map[n] = dirty.map[n] || 1; });
    openTab('station');
    drawDetails();
    var s = stations[name];
    if (pan && s && s.lat !== undefined) map.setView([s.lat, s.lon], Math.max(map.getZoom(), 12));
    api('/api/station/' + encodeURIComponent(name)).then(function (data) {
      if (selected !== name) return;
      if (data.track.length) {
        dropTrack(name);
        tracks[name] = { points: data.track.map(function (p) { return [p[1], p[2], p[0]]; }), line: null };
        dirty.map[name] = 1;
        schedule();
      }
      drawDetails(data.frames);
    }, function () {});
  }

  function drawDetails(rows) {
    var s = stations[selected], box = $('tab-station'), old = box.querySelector('.rows');
    box.textContent = '';
    var back = el('button', '', 'Powrót');
    back.onclick = function () {
      var was = selected;
      selected = null;
      if (was) dirty.map[was] = 1;
      openTab(stationFrom);
    };
    box.appendChild(back);
    if (!s) { box.appendChild(el('p', 'empty', 'Tej stacji już nie ma na liście.')); return; }
    var h = el('h2');
    h.appendChild(symbol(s.symbol));
    h.appendChild(el('span', '', s.name));
    box.appendChild(h);
    box.appendChild(el('p', '', ago(s.ts) + ', ' + howHeard(s)));
    // na górze, żeby nie trzeba było przewijać; tu także do stacji, która nie zgłosiła obsługi wiadomości
    if (s.kind !== 'obiekt' && !(config && s.name === config.call)) {
      var write = box.appendChild(el('button', 'main write-top', 'Wyślij depeszę'));
      write.onclick = function () { openChat(s.name); };
      var ask = box.appendChild(el('button', 'ask-top', 'Zapytaj stację'));
      ask.onclick = function () { zapytania.open(s.name); };
    }
    var dl = el('dl'), d = distance(s);
    function row(label, value) { if (value) { dl.appendChild(el('dt', '', label)); dl.appendChild(el('dd', '', value)); } }
    row('Opis', s.comment);
    row('Status', s.status);
    row('Program', s.app);
    row('Odległość', d && kmText(d.km) + ', azymut ' + d.bearing + '°');
    row('Pozycja', s.lat !== undefined && s.lat.toFixed(5) + ', ' + s.lon.toFixed(5));
    row('Ruch', motionText(s));
    row('Wysokość', s.altitude && s.altitude + ' m n.p.m.');
    row('Pogoda', s.weather && weatherText(s.weather) + (s.ts - (s.weather_ts || s.ts) >= 60 ? ' (' + ago(s.weather_ts) + ')' : ''));
    row('Telemetria', s.telemetry && telemetryLines(s).join('; ') + (s.ts - (s.telemetry_ts || s.ts) >= 60 ? ' (' + ago(s.telemetry_ts) + ')' : ''));
    row('Ścieżka', s.path);
    row('Nadaje', s.sender !== s.name && s.sender);
    row('Pakiety', String(s.count));
    box.appendChild(dl);
    var from = s.sender || s.name;
    if (from !== config.call) {
      var hide = el('button', '', 'Zablokuj ' + from);
      hide.style.margin = '12px 8px 0 0';
      hide.onclick = function () { openTab('blocked'); block(from, true); };
      box.appendChild(hide);
    }
    if (s.lat !== undefined) {
      var show = el('button', '', 'Pokaż na mapie');
      show.style.marginTop = '12px';
      show.onclick = function () { map.setView([s.lat, s.lon], Math.max(map.getZoom(), 13)); };
      box.appendChild(show);
    }
    if (rows) {
      old = el('div', 'rows');
      old.appendChild(el('h3', '', 'Ostatnie pakiety'));
      if (rows.length) {
        var clear = old.appendChild(el('button', '', 'Wyczyść')), of = s.name;
        clear.type = 'button';
        twice(clear, 'Na pewno wyczyścić?', function (b) { api('/api/clear', { what: 'frames', name: of }).catch(failed(b)); });
      }
      rows.forEach(function (f) {
        var line = old.appendChild(el('code', 'raw', clock(f.ts) + '  ' + f.raw));
        if (f.app) line.appendChild(el('div', '', 'Program: ' + f.app));
      });
    }
    if (old) box.appendChild(old);
  }

  // --- ustawienia ---

  function field(name) { return choice($('tab-settings').elements[name]); }
  function fillSettings() {
    ['call', 'lat', 'lon', 'path', 'map', 'map_tone', 'theme', 'station_hours', 'spam_count', 'spam_minutes'].forEach(function (k) { field(k).value = config[k] === null || config[k] === undefined ? '' : config[k]; });
    field('ascii').checked = config.ascii;
    field('transmit').checked = config.transmit;
    ['direwolf', 'aprsis', 'beacon', 'smtp'].forEach(function (g) {
      Object.keys(config[g]).forEach(function (k) {
        var f = field(g + '.' + k);
        if (!f) return;
        if (f.type === 'checkbox') f.checked = config[g][k]; else f.value = config[g][k];
      });
    });
    field('smtp.dsn').value = '';
    field('smtp.password').placeholder = config.smtp.password_set ? 'zapisane, puste = bez zmian' : '';
    showSymbol();
  }
  function readSettings() {
    function coord(name) { var v = field(name).value.trim().replace(',', '.'); return v === '' ? null : v; }
    var out = { call: field('call').value, lat: coord('lat'), lon: coord('lon'), map: field('map').value, map_tone: field('map_tone').value, theme: field('theme').value, station_hours: field('station_hours').value, spam_count: field('spam_count').value, spam_minutes: field('spam_minutes').value, path: field('path').value, ascii: field('ascii').checked, transmit: field('transmit').checked };
    ['direwolf', 'aprsis', 'beacon', 'smtp'].forEach(function (g) {
      out[g] = {};
      Object.keys(config[g]).forEach(function (k) { var f = field(g + '.' + k); if (f) out[g][k] = f.type === 'checkbox' ? f.checked : f.value.trim(); });
    });
    out.smtp.dsn = field('smtp.dsn').value;
    return out;
  }
  var formDirty = false, saving = false;
  $('tab-settings').oninput = $('tab-settings').onchange = function () { formDirty = true; };
  function useConfig(c, fill, quiet) {
    config = c;
    drawBlocked();
    $('own').textContent = c.call || 'Eterion';
    if (fill) { fillSettings(); formDirty = false; }
    else if (!saving && !quiet) {
      $('saved').className = 'bad';
      $('saved').textContent = 'Ustawienia zmieniono w innym miejscu. Zapis je zastąpi.';
    }
    setBase();
    drawOwn();
    refresh();
  }
  function saveConfig(data) {
    saving = true;
    return api('/api/config', data).then(function (c) {
      saving = false;
      useConfig(c, true);
      $('saved').className = '';
      $('saved').textContent = 'Zapisano';
      setTimeout(function () { $('saved').textContent = ''; }, 3000);
    }, function (e) {
      saving = false;
      $('saved').className = 'bad';
      $('saved').textContent = e.message;
    });
  }
  $('tab-settings').onsubmit = function (e) { e.preventDefault(); saveConfig(readSettings()); };
  // wybór wyglądu przestawia też kolory mapy; potem można je zmienić osobno
  field('theme').onchange = function () {
    field('map_tone').value = { jasny: 'jasna', sredni: 'srednia', ciemny: 'ciemna', aprsdroid: 'jasna', wojskowy: '', morski: 'morska', lcd: 'lcd', gg: 'gg' }[this.value];
  };
  field('direwolf.type').onchange = function () {
    var port = field('direwolf.port');
    if (port.value === '8000' || port.value === '8001') port.value = this.value === 'kiss' ? '8001' : '8000';
  };
  field('smtp.encryption').onchange = function () {
    var port = field('smtp.port');
    if (port.value === '587' || port.value === '465') port.value = this.value === 'ssl' ? '465' : '587';
  };
  function showSymbol() {
    $('symbol-now').textContent = '';
    $('symbol-now').appendChild(symbol(field('beacon.symbol').value));
  }
  $('symbols').ontoggle = function () {
    var list = $('symbol-list');
    if (list.firstChild) return;
    '/\\'.split('').forEach(function (table) {
      for (var i = 33; i < 126; i++) {
        var b = el('button');
        b.type = 'button';
        b.dataset.symbol = b.title = table + String.fromCharCode(i);
        b.appendChild(symbol(b.dataset.symbol));
        list.appendChild(b);
      }
    });
    list.onclick = function (e) {
      var b = e.target.closest('button');
      if (!b) return;
      field('beacon.symbol').value = b.dataset.symbol;
      formDirty = true;
      showSymbol();
      $('symbols').open = false;
    };
  };

  $('mail-test').onclick = function () {
    api('/api/mail/test', {}).catch(function (e) { $('mail-state').textContent = e.message; });
  };

  // --- obciążenie kanału ---

  var spammersAsk = 0;
  function readSpammers() {
    var ask = ++spammersAsk;
    api('/api/spammers').then(function (data) {
      if (ask === spammersAsk) drawSpammers(data);
    }, function (e) {
      if (ask !== spammersAsk) return;
      $('spammers').textContent = '';
      $('spammers-empty').textContent = e.message;
      $('spammers-empty').hidden = false;
    });
  }
  function drawSpammers(data) {
    var box = document.createDocumentFragment();
    $('spammers-rule').textContent = 'Od ' + data.count + ' pakietów przez radio w ' + data.minutes + ' min.';
    data.list.forEach(function (s) {
      var li = el('li'), who = el('button', 'who'), hide = el('button', '', 'Zablokuj');
      who.type = hide.type = 'button';
      who.appendChild(el('span', 'name', s.name));
      who.appendChild(el('small', '', s.count + ' pakietów, średnio co ' + (s.every < 120 ? Math.round(s.every) + ' s' : Math.round(s.every / 60) + ' min') + ', ostatni ' + ago(s.last)));
      if (stations[s.name]) who.onclick = function () { select(s.name, true); };
      else who.disabled = true;  // nadaje tylko obiekty: nie ma własnej stacji do pokazania
      hide.onclick = function () {
        hide.disabled = true;
        block(s.name, true).then(function (ok) {
          if (ok) readSpammers();
          else { hide.disabled = false; openTab('blocked'); }  // tam widać, czemu się nie udało
        });
      };
      li.appendChild(who);
      li.appendChild(hide);
      box.appendChild(li);
    });
    $('spammers').textContent = '';
    $('spammers').appendChild(box);
    $('spammers-empty').textContent = 'Nikt nie nadaje za często.';
    $('spammers-empty').hidden = data.list.length > 0;
  }
  $('spammers-set').onclick = function () { openSettings('set-zamulacze'); };

  // --- blokady ---

  function block(call, on) {
    $('block-error').textContent = '';
    return api('/api/block', { call: call, on: on }).then(function (data) {
      config.blocked = data.blocked;
      drawBlocked();
      return true;
    }, function (e) { $('block-error').textContent = e.message; });
  }
  function drawBlocked() {
    var list = (config && config.blocked) || [], box = document.createDocumentFragment();
    list.forEach(function (call) {
      var li = el('li'), b = el('button', '', 'Odblokuj');
      b.type = 'button';
      b.onclick = function () { block(call, false); };
      li.appendChild(el('span', 'name', call));
      li.appendChild(b);
      box.appendChild(li);
    });
    $('blocked').textContent = '';
    $('blocked').appendChild(box);
    $('blocked-empty').hidden = list.length > 0;
  }
  $('block-form').onsubmit = function (e) {
    e.preventDefault();
    var input = this.elements.call, call = input.value.trim();
    if (call) block(call, true).then(function (done) { if (done) input.value = ''; });
  };

  // rozwinięte sekcje ustawień zostają po ponownym otwarciu
  var openSections = (localStorage.getItem('sekcje') || 'set-stacja').split(',');
  function sections() { return Array.prototype.slice.call(document.querySelectorAll('#tab-settings .section')); }
  sections().forEach(function (d) {
    d.open = openSections.indexOf(d.id) >= 0;
    d.addEventListener('toggle', function () {
      localStorage.setItem('sekcje', sections().filter(function (x) { return x.open; }).map(function (x) { return x.id; }).join(',') || '-');
    });
  });
  function openSettings(section) {
    openTab('settings');
    $(section).open = true;
    $(section).scrollIntoView();
  }

  // --- po przeładowaniu strony (zmiana mapy, trybu, wersji) zostajemy tam, gdzie byliśmy ---

  var placed = false;  // dopóki nie odtworzone, nie nadpisujemy zapisanego miejsca
  window.addEventListener('beforeunload', function () {
    if (!placed) return;
    var open = Array.prototype.map.call(document.querySelectorAll('#tab-settings details.section[open]'), function (d) { return d.id; });
    // stacja i rozmowa zależą od danych, więc wracamy na ich listy
    var at = tab === 'station' ? stationFrom : tab === 'chat' ? 'chats' : tab;
    sessionStorage.setItem('miejsce', JSON.stringify({ tab: at, open: open, top: $('tab-' + at).scrollTop }));
  });
  function restorePlace() {
    var was = null;
    try { was = JSON.parse(sessionStorage.getItem('miejsce')); } catch (e) { /* zły zapis */ }
    placed = true;
    if (!was || !$('tab-' + was.tab)) return;
    was.open.forEach(function (id) { if ($(id)) $(id).open = true; });
    openTab(was.tab);
    setTimeout(function () { $('tab-' + was.tab).scrollTop = was.top; }, 100);
  }

  // --- o programie ---

  function drawAbout() {
    if (!$('set-about').open) return;
    $('about-version').textContent = version || '–';
    $('about-call').textContent = (config && config.call) || '–';
    var list = Object.keys(stations).map(function (k) { return stations[k]; });
    $('about-stations').textContent = list.length + ', w tym z radia ' + list.filter(isRadio).length;
    $('about-address').textContent = location.host;
  }
  $('set-about').addEventListener('toggle', drawAbout);

  // --- beacon ---

  // Za wcześnie na ręczne nadanie: sekundy z odpowiedzi programu odliczamy na żywo.
  var beaconWaitEnd = 0, beaconTick = 0;
  function drawBeacon(error) {
    var wait = /można znów nadać za (\d+) s/.exec(error || '');
    if (wait) {
      beaconWaitEnd = Date.now() + wait[1] * 1000;
      if (!beaconTick) beaconTick = setInterval(drawBeacon, 1000);
    } else if (error) beaconWaitEnd = 0;
    var left = Math.ceil((beaconWaitEnd - Date.now()) / 1000);
    if (left > 0) {
      $('beacon-state').textContent = $('beacon-state').title = 'Radiolatarnię można znów nadać za ' + left + ' s';
      return;
    }
    clearInterval(beaconTick);
    beaconTick = 0;
    var b = beaconState, text = error || b.state || '';
    if (!error && b.last && (b.state === 'nadano' || b.state === 'przekazano')) {
      text = (b.state === 'nadano' ? 'Nadano ' : 'Przekazano do Direwolfa ') + ago(b.last) +
        (b.echo.length ? ', powtórzył ' + b.echo.join(', ') : '');
    }
    if (!error && b.next) text += (text ? '. ' : '') + 'Następna o ' + clock(b.next).slice(0, 5);
    $('beacon-state').textContent = text;
    $('beacon-state').title = text;
  }
  $('beacon').onclick = function () {
    var button = this;
    button.disabled = true;
    api('/api/beacon', {}).then(function (b) { beaconState = b; drawBeacon(); }, function (e) { drawBeacon(e.message); })
      .then(function () { setTimeout(function () { button.disabled = false; }, 1500); });
  };

  // --- czat ---

  function drawChats() {
    var list = Object.keys(chats).map(function (k) { return chats[k]; }), unread = 0, box = document.createDocumentFragment();
    list.sort(function (a, b) { return (b.last ? b.last.ts : 0) - (a.last ? a.last.ts : 0); });
    list.forEach(function (c) {
      unread += c.unread;
      var li = el('li'), b = el('button');
      b.dataset.name = c.peer;
      var cells = b.appendChild(el('span', 'cells'));
      cells.appendChild(el('span', 'name', c.peer));
      cells.appendChild(el('small', '', c.last ? ago(c.last.ts) : ''));
      cells.appendChild(el('small', 'note', c.last ? (c.last.dir === 'out' ? 'Ty: ' : '') + c.last.text : 'pusta rozmowa'));
      if (c.unread) cells.appendChild(el('b', 'badge', c.unread));
      li.appendChild(b);
      box.appendChild(li);
    });
    $('chats').textContent = '';
    $('chats').appendChild(box);
    $('chats-empty').hidden = list.length > 0;
    $('chats-clear').parentNode.hidden = !list.length;
    $('unread').hidden = !unread;
    $('unread').textContent = unread;
    document.title = (unread ? '(' + unread + ') ' : '') + (config && config.call ? config.call + ' Eterion' : 'Eterion');
    if (chatPeer) drawPath();
  }
  function drawPath() {
    var own = chats[chatPeer] ? chats[chatPeer].path : null;
    $('chat-path').textContent = 'Ścieżka: ' + ((own === null ? config.path : own) || 'bez przekaźników') + (own === null ? ' (domyślna)' : ' (własna)');
  }
  function openChat(peer, quietly) {
    chatPeer = peer;
    chatRows = [];
    pictures = {};
    $('chat-peer').textContent = peer;
    $('chat-options').open = false;
    drawMessages();
    drawPath();
    var own = chats[peer] ? chats[peer].path : null, form = $('chat-path-form').elements;
    form.own.checked = own !== null;
    form.path.value = own === null ? config.path : own;
    chatPaths.close();
    openTab('chat');
    $('messages').appendChild(spin('Wczytuję rozmowę'));
    loadChat();
    if (!quietly) $('chat-send').elements.text.focus();
  }
  function loadChat() {
    var peer = chatPeer;
    api('/api/chat/' + encodeURIComponent(peer)).then(function (data) {
      if (peer !== chatPeer) return;
      chatRows = data.messages;
      drawMessages();
      markRead();
    }, function (e) { drawMessages(); chatError(e.message); });
  }
  function markRead() {
    if (tab === 'chat' && !document.hidden && chats[chatPeer] && chats[chatPeer].unread) api('/api/chat', { action: 'read', peer: chatPeer });
  }
  function paint(canvas, w, h, black) {
    var zoom = Math.floor(200 / Math.max(w, h)), g;
    canvas.width = w * zoom;
    canvas.height = h * zoom;
    g = canvas.getContext('2d');
    g.fillStyle = '#fff';
    g.fillRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = '#000';
    for (var i = 0; i < w * h; i++) if (black(i)) g.fillRect(i % w * zoom, Math.floor(i / w) * zoom, zoom, zoom);
  }
  var pictures = {};  // gotowe obrazki otwartej rozmowy, żeby nie malować ich przy każdej zmianie listy
  function picture(m) {
    if (!pictures[m.id]) {
      var bytes = atob(m.image.bits), canvas = pictures[m.id] = el('canvas');
      paint(canvas, m.image.w, m.image.h, function (i) { return bytes.charCodeAt(i >> 3) >> (7 - (i & 7)) & 1; });
      canvas.setAttribute('role', 'img');
      canvas.setAttribute('aria-label', m.text);
    }
    return pictures[m.id];
  }
  function progress(m) {
    var got = m.image.count - m.image.left;
    if (m.dir === 'out') return m.state === 'wysylanie' ? (m.image.left ? ', zostało części: ' + m.image.left + ' z ' + m.image.count : ', czekam na potwierdzenie') : '';
    return m.state === 'odebrano' ? '' : (STATE[m.state] ? ', ' + STATE[m.state] : '') + ', części: ' + got + ' z ' + m.image.count;
  }
  function drawMessages() {
    var box = $('messages'), bottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    box.textContent = '';
    chatRows.forEach(function (m) {
      var li = el('li', m.dir), state = clock(m.ts).slice(0, 5);
      li.appendChild(el('div', '', m.text));
      if (m.image && m.image.bits) li.appendChild(picture(m));
      if (m.dir === 'out') {
        state += ', ' + STATE[m.state] + (m.tries > 1 && m.state !== 'potwierdzono' ? ', próba ' + m.tries + ' z 5' : '');
        li.classList.add(m.state);
      } else if (m.source === 'aprsis') state += ', z internetu';
      if (m.image) state += progress(m);
      var small = el('small', '', state + ' ');
      var action = { czeka: 'cancel', przekazano: 'cancel', nadano: 'cancel', brak: 'retry', anulowano: 'retry', odrzucono: 'retry' }[m.dir === 'out' ? m.state : ''] ||
        { zapowiedz: 'cancel', wysylanie: 'cancel', odbieranie: 'cancel', niepelny: 'retry' }[m.state];
      if (action) {
        var b = el('button', '', action === 'cancel' ? 'Przerwij' : m.dir === 'in' ? 'Poproś o resztę' : 'Wyślij ponownie');
        b.onclick = function () { api('/api/chat', { action: action, id: m.id }); };
        small.appendChild(b);
      }
      if (m.image && m.dir === 'out' && /^(zapowiedz|brak|bez_odpowiedzi)$/.test(m.state)) {
        var push = el('button', '', m.state === 'bez_odpowiedzi' ? '⏩ Nadaj jeszcze raz' : '⏩ Nie czekaj');
        push.title = 'Nadaj zapowiedź i od razu wszystkie części, bez czekania na odpowiedź. Dla rozmówcy, który tylko odbiera.';
        push.onclick = function () { api('/api/chat', { action: 'push', id: m.id }); };
        small.appendChild(push);
      }
      li.appendChild(small);
      box.appendChild(li);
    });
    if (bottom) box.scrollTop = box.scrollHeight;
  }
  function chatError(text) { $('chat-count').className = text ? 'bad' : ''; $('chat-count').textContent = text || ''; }
  $('chat-new').onsubmit = function (e) {
    e.preventDefault();
    var peer = this.elements.to.value.trim().toUpperCase();
    if (!peer) return;
    this.elements.to.value = '';
    openChat(peer);
  };
  $('chats').onclick = function (e) { var b = e.target.closest('button'); if (b) openChat(b.dataset.name); };
  $('chat-back').onclick = function () { chatPeer = null; openTab('chats'); };
  $('chat-path-form').onsubmit = function (e) {
    e.preventDefault();
    api('/api/chat', { action: 'path', peer: chatPeer, path: this.elements.own.checked ? this.elements.path.value : null })
      .then(function () { $('chat-options').open = false; chatError(); }, function (e) { chatError(e.message); });
  };
  $('chat-path-form').elements.path.oninput = function () { $('chat-path-form').elements.own.checked = true; };
  var deleteArmed = 0;
  $('chat-delete').onclick = function () {
    var b = this;
    if (Date.now() - deleteArmed < 4000) {
      deleteArmed = 0;
      b.textContent = 'Usuń rozmowę';
      api('/api/chat', { action: 'delete', peer: chatPeer }).then(function () { chatPeer = null; openTab('chats'); });
      return;
    }
    deleteArmed = Date.now();
    b.textContent = 'Kliknij jeszcze raz, żeby usunąć';
    setTimeout(function () { b.textContent = 'Usuń rozmowę'; }, 4000);
  };
  var text = $('chat-send').elements.text;
  text.oninput = function () {
    var n = text.value.trim().length;
    chatError();
    $('chat-count').textContent = n > 67 ? n + ' znaków, pójdzie w ' + Math.ceil(n / 67) + ' lub więcej depeszach' : n ? n + ' z 67' : '';
  };
  text.onkeydown = function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('chat-send').onsubmit(e); }
  };
  $('chat-send').onsubmit = function (e) {
    e.preventDefault();
    var value = text.value;
    if (!value.trim()) return;
    text.value = '';
    api('/api/message', { to: chatPeer, text: value }).then(function () { chatError(); }, function (e) { text.value = value; chatError(e.message); });
  };
  document.addEventListener('visibilitychange', markRead);

  // --- wysyłanie obrazka ---

  var imageForm = (function (f) {
    return { caption: f.caption, file: f.file, light: f.light, digi: f.digi,
      font: choice(f.font), place: choice(f.place), side: choice(f.side), look: choice(f.look) };
  }($('image-dialog').querySelector('form').elements));
  var photo = null, turned = 0, inverted = false, ready = null, sizeTimer = 0, imageTo = null;
  function imageInfo(text, bad) { $('image-info').className = bad ? 'bad' : ''; $('image-info').textContent = text; }
  function canvasOf(w, h) { var c = el('canvas'); c.width = w; c.height = h; return c; }
  /* Zmniejsza po połowie, bo starsze przeglądarki przy dużej różnicy gubią cienkie linie */
  function shrink(source, w, h) {
    var sw = source.naturalWidth || source.width, sh = source.naturalHeight || source.height, first = true;
    while (true) {
      var last = sw <= w * 2 && sh <= h * 2;
      var nw = last ? w : Math.max(w, Math.ceil(sw / 2)), nh = last ? h : Math.max(h, Math.ceil(sh / 2));
      var c = canvasOf(nw, nh), g = c.getContext('2d');
      if (first) { g.fillStyle = '#fff'; g.fillRect(0, 0, nw, nh); }
      g.drawImage(source, 0, 0, nw, nh);
      if (last) return c;
      source = c; sw = nw; sh = nh; first = false;
    }
  }
  /* Tekst literami z punktów: wiersze, które się mieszczą, i liczba znaków, które się nie zmieściły */
  function layout(side) {
    var big = imageForm.font.value === 'duza', font = CZCIONKA[big ? 'zwykla' : imageForm.font.value], zoom = big ? 2 : 1;
    var step = (font.h + (font.h > 6 ? 1 : 0)) * zoom, columns = Math.floor(side / (font.w * zoom)), lines = [], line = '';
    var most = Math.floor(side / step);
    imageForm.caption.value.split(/\s+/).forEach(function (word) {
      if (!word) return;
      if (line && line.length + 1 + word.length > columns) { lines.push(line); line = ''; }
      line += (line ? ' ' : '') + word;
      while (line.length > columns) { lines.push(line.slice(0, columns)); line = line.slice(columns); }
    });
    if (line) lines.push(line);
    return { font: font, zoom: zoom, step: step, columns: columns, most: most, lines: lines.slice(0, most), lost: lines.slice(most).join(' ').length };
  }
  function write(black, w, h, text, top) {
    var font = text.font, zoom = text.zoom, dots = [];
    text.lines.forEach(function (line, n) {
      var left = Math.floor((w - line.length * font.w * zoom + zoom) / 2);
      line.split('').forEach(function (c, k) {
        var at = CZCIONKA.znaki.indexOf(c === ' ' ? c : CZCIONKA.znaki.indexOf(c) < 0 ? '?' : c) * font.h * 2;
        for (var y = 0; at >= 0 && y < font.h * zoom; y++) {
          var row = parseInt(font.rows.substr(at + Math.floor(y / zoom) * 2, 2), 16);
          for (var x = 0; x < font.w * zoom; x++) {
            if (row >> (font.w - 1 - Math.floor(x / zoom)) & 1) dots.push([left + k * font.w * zoom + x, top + n * text.step + y]);
          }
        }
      });
    });
    function put(x, y, value) { if (x >= 0 && y >= 0 && x < w && y < h) black[y * w + x] = value; }
    dots.forEach(function (d) {  // biała obwódka, żeby litery było widać na ciemnym tle
      for (var i = 0; i < 9; i++) put(d[0] + i % 3 - 1, d[1] + Math.floor(i / 3) - 1, false);
    });
    dots.forEach(function (d) { put(d[0], d[1], true); });
  }
  /* Zdjęcie zmniejszone do pola, w odcieniach szarości */
  function grays(maxW, maxH) {
    var pw = photo.naturalWidth, ph = photo.naturalHeight, side = turned % 2;
    var scale = Math.min((side ? maxH : maxW) / pw, (side ? maxW : maxH) / ph);
    var w = Math.max(8, Math.round(pw * scale)), h = Math.max(8, Math.round(ph * scale)), c = shrink(photo, w, h);
    if (turned) {
      var t = side ? canvasOf(h, w) : canvasOf(w, h), g = t.getContext('2d');
      g.translate(t.width / 2, t.height / 2);
      g.rotate(turned * Math.PI / 2);
      g.drawImage(c, -w / 2, -h / 2);
      c = t;
    }
    var d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, out = [];
    for (var i = 0; i < d.length; i += 4) out.push(d[i] * .299 + d[i + 1] * .587 + d[i + 2] * .114);
    return { w: c.width, h: c.height, v: out };
  }
  /* Próg, który najlepiej dzieli punkty na ciemne i jasne (metoda Otsu) */
  function threshold(v) {
    var hist = [], sum = 0, i, dark = 0, darkSum = 0, best = -1, first = 128, last = 128;
    for (i = 0; i < 256; i++) hist.push(0);
    v.forEach(function (x) { x = Math.round(x); hist[x]++; sum += x; });
    for (i = 0; i < 255; i++) {
      dark += hist[i];
      darkSum += i * hist[i];
      if (!dark || dark === v.length) continue;
      var d = darkSum / dark - (sum - darkSum) / (v.length - dark), score = dark * (v.length - dark) * d * d;
      if (score > best) { best = score; first = last = i; } else if (score === best) last = i;
    }
    return (first + last) / 2 + .5;
  }
  function dots(maxW, maxH) {
    var p = grays(maxW, maxH), w = p.w, v = p.v, light = +imageForm.light.value, black = [], n = w * p.h, i;
    var limit = (imageForm.look.value === 'kreska' ? threshold(v) : 128) - light * 1.2;
    for (i = 0; i < n; i++) {
      black[i] = v[i] < limit;
      if (imageForm.look.value === 'zdjecie') {  // rozprasza błąd na sąsiadów (Floyd-Steinberg)
        var error = (v[i] - (black[i] ? 0 : 255)) / 16, x = i % w;
        if (x < w - 1) v[i + 1] += error * 7;
        if (x) v[i + w - 1] += error * 3;
        v[i + w] += error * 5;
        if (x < w - 1) v[i + w + 1] += error;
      }
      black[i] = black[i] !== inverted;
    }
    return { w: w, h: p.h, black: black };
  }
  function drawImage() {
    if (!photo) return;
    var side = +imageForm.side.value, text = layout(side), tall = text.lines.length * text.step, p, bytes = [], i;
    var plain = photo === 'tekst', place = imageForm.place.value, room = $('image-room');
    var under = !plain && place === 'pod' && tall > 0;
    function fit(height) {  // zostawia tyle wierszy, ile wejdzie w podaną wysokość
      text.most = Math.floor(height / text.step);
      text.lost += text.lines.slice(text.most).join(' ').length;
      text.lines = text.lines.slice(0, text.most);
      tall = text.lines.length * text.step;
    }
    if (!plain && place === 'pod') fit(side / 2);  // obrazek ma zostać widoczny, więc tekst dostaje najwyżej połowę
    imageForm.place.disabled = imageForm.look.disabled = imageForm.light.disabled = $('image-turn').disabled = $('image-invert').disabled = plain;
    if (plain) {
      p = { w: side, h: Math.max(8, tall + 1), black: [] };
      p.h = Math.min(side, p.h);
    } else p = dots(side, under ? side - tall : side);
    if (!plain && place !== 'pod') fit(p.h);
    room.className = 'caption' + (text.lost ? ' bad' : '');
    room.textContent = (text.lost ? 'Nie zmieściło się znaków: ' + text.lost + '. ' : '') + 'Zmieści się znaków w wierszu: ' + text.columns + ', wierszy: ' + text.most + '.';
    if (under) {  // obrazek na środku, tekst na białym pasku pod nim
      var wide = { w: side, h: p.h + tall, black: [] }, shift = Math.floor((side - p.w) / 2);
      for (i = 0; i < p.w * p.h; i++) if (p.black[i]) wide.black[Math.floor(i / p.w) * side + shift + i % p.w] = true;
      p = wide;
    }
    if (tall) write(p.black, p.w, p.h, text, plain || place === 'gora' ? Math.min(1, p.h - tall) : place === 'srodek' ? Math.floor((p.h - tall) / 2) : p.h - tall + (text.step > text.font.h * text.zoom ? 1 : 0));
    var w = p.w, black = p.black;
    for (i = 0; i < w * p.h; i++) {
      if (i % 8 === 0) bytes.push(0);
      if (black[i]) bytes[bytes.length - 1] |= 128 >> i % 8;
    }
    paint($('image-view'), w, p.h, function (k) { return black[k]; });
    ready = { w: w, h: p.h, bits: btoa(String.fromCharCode.apply(null, bytes)) };
    $('image-ok').disabled = plain && !tall;
    clearTimeout(sizeTimer);
    sizeTimer = setTimeout(function () {
      var asked = ready;
      if (!asked) return;
      api('/api/image/size', asked).then(function (r) {
        if (asked === ready) imageInfo(w + 'x' + p.h + ', ramek z treścią: ' + r.parts + ', co najmniej ' + (r.seconds < 60 ? r.seconds + ' s' : Math.ceil(r.seconds / 60) + ' min') + ' nadawania');
      }, function (e) { if (asked === ready) imageInfo(e.message, true); });
    }, 250);
  }
  function closeImage() {
    clearTimeout(sizeTimer);
    wanted++;
    photo = ready = null;
    imageForm.file.value = '';
    $('image-dialog').hidden = true;
  }
  function markPick(name) {
    Array.prototype.forEach.call($('image-picks').children, function (b) { b.setAttribute('aria-pressed', b.dataset.name === name); });
  }
  function usePhoto(value) {
    photo = value;
    turned = 0;
    $('image-work').hidden = false;
    drawImage();
  }
  function loadPhoto(url, current, done) {
    var img = new Image();
    photo = ready = null;
    $('image-ok').disabled = true;
    imageInfo('Wczytuję obrazek');
    img.onload = function () { done(); if (current()) usePhoto(img); };
    img.onerror = function () {
      done();
      if (!current()) return;
      $('image-work').hidden = true;
      imageInfo('Nie umiem otworzyć tego pliku. Wybierz obrazek PNG albo JPG.', true);
    };
    img.src = url;
  }
  var wanted = 0;  // liczy się tylko ostatni wybór
  function fillPicks() {
    var first = el('button', '', 'Sam tekst');
    first.type = 'button';
    first.dataset.name = '';
    $('image-picks').appendChild(first);
    OBRAZKI.forEach(function (p) {
      var b = el('button'), img = el('img');
      b.type = 'button';
      b.title = p[1];
      b.dataset.name = p[0];
      img.alt = p[1];
      img.src = '/obrazki/' + p[0] + '.png';
      b.appendChild(img);
      $('image-picks').appendChild(b);
    });
  }
  $('image-picks').onclick = function (e) {
    var b = e.target.closest('button'), mine = ++wanted;
    if (!b) return;
    markPick(b.dataset.name);
    imageForm.file.value = '';
    imageForm.look.value = 'kreska';
    imageForm.light.value = 0;
    if (b.dataset.name) loadPhoto('/obrazki/' + b.dataset.name + '.png', function () { return mine === wanted; }, function () {});
    else { ready = null; usePhoto('tekst'); imageForm.caption.focus(); }
  };
  $('chat-image').onclick = function () {
    if (!$('image-picks').firstChild) fillPicks();
    markPick(null);
    imageForm.caption.value = '';
    imageTo = chatPeer;
    wanted++;
    photo = ready = null;
    turned = 0;
    inverted = false;
    $('image-invert').setAttribute('aria-pressed', false);
    imageForm.light.value = 0;
    imageForm.digi.checked = false;
    $('image-title').textContent = 'Wyślij obrazek do ' + chatPeer;
    $('image-work').hidden = true;
    $('image-ok').disabled = true;
    imageInfo('Rozmówca też musi używać Eterion w wersji co najmniej 0.9.0.');
    $('image-dialog').hidden = false;
    $('image-picks').firstChild.focus();
  };
  imageForm.file.onchange = function () {
    var file = this.files[0], mine = ++wanted;
    if (!file) return;
    var url = URL.createObjectURL(file);
    markPick(null);
    loadPhoto(url, function () { return mine === wanted; }, function () { URL.revokeObjectURL(url); });
  };
  imageForm.caption.oninput = imageForm.font.onchange = imageForm.place.onchange = imageForm.side.onchange = imageForm.look.onchange = imageForm.light.oninput = drawImage;
  $('image-turn').onclick = function () { turned = (turned + 1) % 4; drawImage(); };
  $('image-invert').onclick = function () { inverted = !inverted; this.setAttribute('aria-pressed', inverted); drawImage(); };
  $('image-close').onclick = $('image-cancel').onclick = closeImage;
  $('image-dialog').onkeydown = function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') { e.stopPropagation(); closeImage(); }
  };
  $('image-dialog').querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    if (!ready) return;
    $('image-ok').disabled = true;
    api('/api/image', { to: imageTo, w: ready.w, h: ready.h, bits: ready.bits, digi: imageForm.digi.checked })
      .then(closeImage, function (e) { imageInfo(e.message, true); $('image-ok').disabled = false; });
  };

  // --- wybór ścieżki: podstawowe i przez przekaźniki, które tu naprawdę słychać ---

  var pathLine = null;
  function showPathLine(item, digis, peer) {
    if (pathLine) { map.removeLayer(pathLine); pathLine = null; }
    if (!item || config.lat === null) return;
    var points = [[config.lat, config.lon]];
    item.digis.forEach(function (n) { if (digis[n] && digis[n].lat !== undefined) points.push([digis[n].lat, digis[n].lon]); });
    var end = peer && stations[peer];
    if (end && end.lat !== undefined) points.push([end.lat, end.lon]);
    if (points.length < 2) return;
    pathLine = G.polyline(points, { color: '#e8590c', weight: 4 * scales.l, dashArray: '8 7', interactive: false }).addTo(map);
    if (!map.getBounds().contains(pathLine.getBounds())) map.fitBounds(pathLine.getBounds(), { padding: [40, 40], maxZoom: map.getZoom() });
  }
  function times(n) { return n === 1 ? 'raz' : n + ' razy'; }
  function pathNote(item, part) {
    if (part === 'basic') {
      if (!item.skill) return item.note;
      return item.note + (item.digis.length ? ' Tu obsługuje to: ' + item.digis.join(', ') + '.' : ' Nie wiadomo jeszcze, czy robi to któryś przekaźnik, który Cię słyszy.');
    }
    if (part === 'peer') return item.path ? 'Tędy przyszła ostatnia ramka rozmówcy, tylko w drugą stronę.' : 'Słyszysz rozmówcę bezpośrednio.';
    if (item.then) return 'Najpierw ' + item.digis[0] + ', potem duży przekaźnik, na przykład ' + item.then.join(' albo ') + '.';
    if (item.link) return item.digis[1] + ' słyszy ' + item.digis[0] + ' (' + times(item.link) + ').';
    var s = stations[item.path], d = s && distance(s);
    return 'Powtórzył Twoją ramkę ' + times(item.us) + (item.ts ? ', ostatnio ' + ago(item.ts) : '') + (d ? ', ' + kmText(d.km) + ' stąd' : '') + '.';
  }
  function pathPicker(after, input, peerOf) {
    var box = el('div', 'paths'), toggle = el('button', '', 'Podpowiedz ścieżkę'), list = el('div', 'list');
    toggle.type = 'button';
    list.hidden = true;
    box.appendChild(toggle);
    box.appendChild(list);
    after.parentNode.insertBefore(box, after.nextSibling);
    function close() { list.hidden = true; toggle.textContent = 'Podpowiedz ścieżkę'; showPathLine(null); }
    function fill(data, peer) {
      list.textContent = '';
      [['basic', 'Podstawowe'], ['peer', 'Sprawdzona droga do ' + peer], ['heard', 'Przez przekaźniki, które Cię słyszą']].forEach(function (part) {
        if (part[0] === 'peer' && !data.peer.length) return;
        list.appendChild(el('h4', '', part[1]));
        if (!data[part[0]].length) list.appendChild(el('p', '', 'Żaden przekaźnik nie powtórzył jeszcze Twojej ramki. Lista uzupełni się sama, na przykład po nadaniu radiolatarni.'));
        data[part[0]].forEach(function (item) {
          var b = el('button'), digi = part[0] === 'heard' && item.digis.length === 1 && data.digis[item.path];
          b.type = 'button';
          b.appendChild(el('b', '', item.path || 'bez przekaźników'));
          if (item.path === data.default) b.appendChild(el('em', '', 'domyślna'));
          if (digi && digi.wide1) b.appendChild(el('em', '', 'WIDE1-1'));
          if (digi && digi.widen) b.appendChild(el('em', '', 'WIDE2'));
          b.appendChild(el('small', '', pathNote(item, part[0])));
          b.onmouseenter = b.onfocus = function () { showPathLine(item, data.digis, peer); };
          b.onmouseleave = b.onblur = function () { showPathLine(null); };
          b.onclick = function () {
            input.value = item.path;
            if (input === field('path')) formDirty = true;
            if (input.oninput) input.oninput();
            close();
          };
          list.appendChild(b);
        });
      });
    }
    toggle.onclick = function () {
      if (!list.hidden) { close(); return; }
      var peer = peerOf ? peerOf() : null;
      list.hidden = false;
      toggle.textContent = 'Zwiń podpowiedzi';
      list.textContent = '';
      list.appendChild(spin('Sprawdzam przekaźniki'));
      api('/api/paths' + (peer ? '/' + encodeURIComponent(peer) : '')).then(function (data) {
        if (!peerOf || peer === peerOf()) fill(data, peer);
      }, function (e) { list.textContent = ''; list.appendChild(el('p', '', e.message)); });
    };
    return { close: close };
  }
  pathPicker(field('path').closest('.pair'), field('path'));
  var chatPaths = pathPicker($('chat-path-form').elements.path, $('chat-path-form').elements.path, function () { return chatPeer; });

  // --- biuletyny ---

  var bulletinForm = $('bulletin-form').elements;
  var bulletinPaths = pathPicker(bulletinForm.path.parentNode, bulletinForm.path);
  function drawBulletins(rows) {
    bulletins = rows || bulletins;
    if (tab !== 'bulletins') return;
    var box = document.createDocumentFragment();
    bulletins.forEach(function (b) {
      var li = el('li'), mine = b.dir === 'out', state = ago(b.ts);
      li.appendChild(el('span', 'name ' + (mine ? 'nadane' : b.source), (mine ? 'Ty' : b.sender) + ', nr ' + b.slot));
      li.appendChild(el('div', '', b.text));
      if (mine) state = !b.left ? 'zakończony, ' + state : b.due <= now() ? 'czeka na nadanie' : 'nadano ' + state + ', zostało nadań: ' + b.left + ', następne o ' + clock(b.due).slice(0, 5);
      var small = el('small', '', state + ', ścieżka: ' + (b.path || 'brak') + ' ');
      if (mine && b.left) {
        var stop = el('button', '', 'Przerwij');
        stop.onclick = function () { stop.disabled = true; api('/api/bulletin', { action: 'stop', id: b.id }); };
        small.appendChild(stop);
      }
      li.appendChild(small);
      box.appendChild(li);
    });
    $('bulletins').textContent = '';
    $('bulletins').appendChild(box);
    $('bulletins-empty').hidden = bulletins.length > 0;
  }
  bulletinForm.text.oninput = function () {
    $('bulletin-state').className = '';
    $('bulletin-state').textContent = this.value ? this.value.length + ' z 67' : '';
  };
  $('bulletin-form').onsubmit = function (e) {
    e.preventDefault();
    var button = this.querySelector('button.main'), state = $('bulletin-state');
    button.disabled = true;
    api('/api/bulletin', { slot: bulletinForm.slot.value, text: bulletinForm.text.value, path: bulletinForm.path.value, repeat: choice(bulletinForm.repeat).value })
      .then(function () { bulletinForm.text.value = ''; state.className = ''; state.textContent = 'Przekazano do nadania'; },
        function (e) { state.className = 'bad'; state.textContent = e.message; })
      .then(function () { button.disabled = false; });
  };

  // --- okienko mojej stacji ---

  var stationForm = $('station-dialog').querySelector('form').elements;
  var stationPaths = pathPicker(stationForm.path.parentNode, stationForm.path);
  function symbolButtons(list, choose) {
    '/\\'.split('').forEach(function (table) {
      for (var i = 33; i < 126; i++) {
        var b = el('button');
        b.type = 'button';
        b.dataset.symbol = b.title = table + String.fromCharCode(i);
        b.appendChild(symbol(b.dataset.symbol));
        list.appendChild(b);
      }
    });
    list.onclick = function (e) {
      var b = e.target.closest('button');
      if (b) choose(b.dataset.symbol);
    };
  }
  var chosenSymbol = '';
  function chooseSymbol(code) {
    chosenSymbol = code;
    $('station-symbol').textContent = '';
    $('station-symbol').appendChild(symbol(code));
    var buttons = $('station-symbols').children;
    for (var i = 0; i < buttons.length; i++) buttons[i].setAttribute('aria-pressed', buttons[i].dataset.symbol === code);
  }
  function closeStationDialog() {
    stationPaths.close();
    $('station-dialog').hidden = true;
  }
  $('own').onclick = function () {
    if (!config) return;
    if (!$('station-symbols').firstChild) symbolButtons($('station-symbols'), chooseSymbol);
    stationForm.call.value = config.call;
    stationForm.path.value = config.path;
    $('station-error').textContent = '';
    chooseSymbol(config.beacon.symbol);
    $('station-dialog').hidden = false;
    stationForm.call.focus();
  };
  $('station-cancel').onclick = $('station-close').onclick = closeStationDialog;
  $('station-dialog').onkeydown = function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') { e.stopPropagation(); closeStationDialog(); }
  };
  $('station-dialog').querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    var data = Object.assign({}, config, {
      call: stationForm.call.value, path: stationForm.path.value,
      beacon: Object.assign({}, config.beacon, { symbol: chosenSymbol })
    });
    saving = true;
    api('/api/config', data).then(function (c) {
      saving = false;
      useConfig(c, true);
      closeStationDialog();
    }, function (err) {
      saving = false;
      $('station-error').textContent = err.message;
    });
  };

  // --- okienko beacona ---

  var beaconForm = $('beacon-dialog').querySelector('form').elements;
  var beaconPaths = pathPicker(beaconForm.path.closest('.pair'), beaconForm.path);
  var beaconSymbol = '';
  function chooseBeaconSymbol(code) {
    beaconSymbol = code;
    $('beacon-symbol').textContent = '';
    $('beacon-symbol').appendChild(symbol(code));
    var buttons = $('beacon-symbols').children;
    for (var i = 0; i < buttons.length; i++) buttons[i].setAttribute('aria-pressed', buttons[i].dataset.symbol === code);
  }
  function closeBeaconDialog() {
    beaconPaths.close();
    $('beacon-dialog').hidden = true;
  }
  function openBeaconDialog() {
    if (!config) return;
    if (!$('beacon-symbols').firstChild) symbolButtons($('beacon-symbols'), chooseBeaconSymbol);
    beaconForm.enabled.checked = config.beacon.enabled;
    beaconForm.minutes.value = config.beacon.minutes;
    beaconForm.comment.value = config.beacon.comment;
    beaconForm.path.value = config.path;
    beaconForm.ascii.checked = config.ascii;
    $('beacon-error').textContent = '';
    chooseBeaconSymbol(config.beacon.symbol);
    $('beacon-dialog').hidden = false;
    $('beacon-close').focus();
  }
  $('beacon-setup').onclick = openBeaconDialog;
  $('beacon-cancel').onclick = $('beacon-close').onclick = closeBeaconDialog;
  $('beacon-dialog').onkeydown = function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') { e.stopPropagation(); closeBeaconDialog(); }
  };
  $('beacon-dialog').querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    var data = Object.assign({}, config, {
      path: beaconForm.path.value, ascii: beaconForm.ascii.checked,
      beacon: Object.assign({}, config.beacon, {
        enabled: beaconForm.enabled.checked, minutes: beaconForm.minutes.value.trim(),
        comment: beaconForm.comment.value.trim(), symbol: beaconSymbol
      })
    });
    saving = true;
    api('/api/config', data).then(function (c) {
      saving = false;
      useConfig(c, true);
      closeBeaconDialog();
    }, function (err) {
      saving = false;
      $('beacon-error').textContent = err.message;
    });
  };

  // --- podgląd zdalnego sterowania ---

  // Strona otwarta w trybie „interfejs” mówi serwerowi, co pokazuje. Okno na serwerze to wyświetla i może za nią podążać.
  var VIEWS = { stations: 'Stacje', station: 'Stacja', weather: 'Meteo', telemetry: 'Telemetria', spammers: 'Obciążenie', chats: 'Depesze', chat: 'Rozmowa z',
    bulletins: 'Biuletyn', frames: 'Pakiety', console: 'Direwolf', blocked: 'Blokady', settings: 'Ustawienia' };
  function tellView() {
    if (!remoteMe || viewTimer) return;
    viewTimer = setTimeout(function () {
      viewTimer = 0;
      var c = map.getCenter(), data = JSON.stringify({ tab: tab, name: tab === 'station' ? selected : tab === 'chat' ? chatPeer : null,
        map: [+c.lat.toFixed(5), +c.lng.toFixed(5), map.getZoom()] });
      if (data === toldView) return;
      toldView = data;
      // bez api(), żeby przesuwanie mapy nie pokazywało kręciołka
      fetch('/api/remote', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: data }).catch(function () { toldView = ''; });
    }, 300);
  }
  function drawRemote(r) {
    if (!r) return;
    if (r.me !== undefined) { remoteMe = r.me; serwer.remote(!!r.me); }
    remote = r;
    var c = remoteMe ? null : r.clients[0], last = r.log[0];
    if ($('remote').hidden === !!c) {
      $('remote').hidden = !c;
      map.invalidateSize({ pan: false });
    }
    if (!c) { setFollow(false); return; }
    if (following && !r.clients.some(function (x) { return x.name === following; })) setFollow(false);
    // przy kilku interfejsach pokazujemy ten, za którym idziemy, albo ten, który coś ostatnio zrobił
    r.clients.forEach(function (x) { if (x.name === (following || (last && last.name))) c = x; });
    shownRemote = c.name;
    $('remote-who').textContent = '⇄ ' + c.name + (r.clients.length > 1 ? ' (podłączonych: ' + r.clients.length + ')' : '');
    $('remote-view').textContent = c.view ? 'ma otwarte: ' + (VIEWS[c.view.tab] || c.view.tab) + (c.view.name ? ' ' + c.view.name : '') : 'jest podłączony';
    $('remote-last').textContent = last ? clock(last.ts) + ' ' + last.text : '';
    if (!$('remote-log').hidden) drawRemoteLog();
    if (following) follow(c.view);
  }
  function drawRemoteLog() {
    var box = $('remote-log');
    box.textContent = '';
    remote.log.forEach(function (l) { box.appendChild(el('li', '', clock(l.ts) + ' ' + l.name + ': ' + l.text)); });
  }
  function setFollow(name) {
    following = name;
    followed = '';
    $('remote-follow').setAttribute('aria-pressed', !!name);
  }
  function follow(view) {
    var place = view && JSON.stringify(view);
    if (!view || place === followed) return;
    var before = followed ? JSON.parse(followed) : {};
    followed = place;
    if (view.map) map.setView([view.map[0], view.map[1]], view.map[2]);
    if (view.tab === before.tab && view.name === before.name) return;
    if (view.tab === 'station') { if (view.name) select(view.name, false); }
    else if (view.tab === 'chat') { if (view.name) openChat(view.name, true); }
    else if (VIEWS[view.tab]) openTab(view.tab);
  }
  $('remote-follow').onclick = function () {
    setFollow(following ? false : shownRemote);
    drawRemote(remote);
  };
  $('remote-more').onclick = function () {
    var open = $('remote-log').hidden;
    $('remote-log').hidden = !open;
    this.setAttribute('aria-expanded', open);
    if (open) drawRemoteLog();
    map.invalidateSize({ pan: false });
  };

  // --- zamykanie programu ---

  var quitArmed = 0;
  function windowOnly() { return mode === 'serwer' && !remoteMe; }
  function disarmQuit() {
    quitArmed = 0;
    $('quit').textContent = '✕';
    $('quit').classList.remove('armed');
  }
  $('quit').onclick = function () {
    if (!quitArmed) {
      $('quit').textContent = windowOnly() ? 'Zamknąć okno?' : 'Zamknąć program?';
      $('quit').classList.add('armed');
      quitArmed = setTimeout(disarmQuit, 4000);
      return;
    }
    clearTimeout(quitArmed);
    disarmQuit();
    closing = true;
    // w trybie „serwer” okno jest tylko podglądem, więc krzyżyk nie wyłącza serwera
    if (windowOnly()) $('closed').querySelector('p').textContent = 'Zamknięte jest tylko okno. Serwer działa dalej.';
    (windowOnly() ? Promise.resolve() : api('/api/quit', {})).then(function () {
      if (events) events.close();
      $('lost').hidden = true;
      $('closed').hidden = false;
      document.title = 'APRS-ZAMKNIJ';  // po tym tytule okno programu (aprs-okno) się zamyka
      window.close();  // w zwykłej przeglądarce zadziała, jeśli pozwoli
    }, function (e) { closing = false; drawBeacon(e.message); });
  };

  function pick(on) {
    picking = on;
    $('pick').hidden = !on;
    document.body.classList.toggle('picking', on);
  }
  // Przycisk kasujący działa dopiero po drugim kliknięciu
  function twice(b, question, action) {
    var label = b.textContent, timer = 0;
    function reset() { clearTimeout(timer); timer = 0; b.textContent = label; b.classList.remove('armed'); }
    b.onclick = function () {
      if (timer) { reset(); action(b); return; }
      b.textContent = question;
      b.classList.add('armed');
      timer = setTimeout(reset, 4000);
    };
  }
  function failed(b) { return function (e) { b.title = e.message; b.textContent = 'Nie udało się'; }; }
  twice($('frames-clear'), 'Na pewno wyczyścić?', function (b) { api('/api/clear', { what: 'frames' }).catch(failed(b)); });
  twice($('chats-clear'), 'Usunąć wszystkie rozmowy?', function (b) { api('/api/clear', { what: 'chats' }).catch(failed(b)); });
  twice($('chat-clear'), 'Usunąć depesze?', function () {
    api('/api/chat', { action: 'clear', peer: chatPeer }).catch(function (e) { chatError(e.message); });
  });

  // --- tryb pracy w ustawieniach (zawsze tego komputera, także w trybie „interfejs”) ---

  var localMode = '';
  function drawMode(m) {
    localMode = m;
    Array.prototype.forEach.call($('mode-pick').querySelectorAll('button'), function (b) {
      b.setAttribute('aria-pressed', b.dataset.mode === m);
      b.classList.toggle('main', b.dataset.mode === m);
    });
  }
  if (localStorage.getItem('nowy-serwer')) {
    localStorage.removeItem('nowy-serwer');
    $('nowy-serwer').hidden = false;
  }
  $('nowy-serwer-ok').onclick = function () {
    $('nowy-serwer').hidden = true;
    map.invalidateSize({ pan: false });
  };
  function askMode() { fetch('/tryb/stan', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (s) {
    drawMode(s.mode);
    $('autostart').checked = !!s.autostart;
  }).catch(function () {}); }
  // nie jest częścią ustawień stacji, więc nie oznacza formularza jako zmienionego
  $('autostart').oninput = function (e) { e.stopPropagation(); };
  $('autostart').onchange = function (e) {
    e.stopPropagation();
    var box = this;
    api('/tryb/autostart', { on: box.checked }).then(function (s) { box.checked = s.autostart; },
      function (e) { box.checked = !box.checked; $('autostart-info').textContent = e.message; });
  };
  askMode();
  $('set-tryb').addEventListener('toggle', askMode);
  function afterRestart(boot, m, left) {
    fetch('/tryb/stan', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (s) {
      if (s.boot === boot) throw new Error('jeszcze stary');
      if (m === 'serwer') localStorage.setItem('nowy-serwer', '1');  // po odświeżeniu strona powie, że program działa w tle
      location.reload();
    }).catch(function () {
      if (left) setTimeout(function () { afterRestart(boot, m, left - 1); }, 1000);
      else $('mode-info').textContent = 'Program nie uruchomił się ponownie. Kliknij jego ikonę.';
    });
  }
  Array.prototype.forEach.call($('mode-pick').querySelectorAll('button'), function (b) {
    var m = b.dataset.mode;
    if (m === 'interfejs') { b.onclick = function () { location.href = '/tryb/'; }; return; }
    twice(b, 'Uruchomić ponownie?', function () {
      if (m === localMode) return;
      $('mode-info').textContent = 'Uruchamiam program ponownie…';
      api('/tryb/ustaw', { mode: m }).then(function (s) {
        if (s.restart) afterRestart(s.boot, m, 60);
        else location.reload();
      }, function (e) { $('mode-info').textContent = e.message; });
    });
  });
  var serwer = window.Serwer({ api: api, twice: twice });
  $('pick-start').onclick = function () { pick(true); };
  $('pick-cancel').onclick = function () { pick(false); };
  map.on('click', function (e) {
    if (!picking) return;
    pick(false);
    var p = e.latlng.wrap();
    formDirty = true;
    field('lat').value = p.lat.toFixed(5);
    field('lon').value = p.lng.toFixed(5);
    $('saved').className = '';
    $('saved').textContent = 'Kliknij „Zapisz”, żeby zachować pozycję';
  });
  $('map-update').onclick = function () { (mapState.running ? mapStop : mapStart)(); };

  // --- konsola Direwolfa: dopytujemy o nowe linie tylko, gdy zakładka jest widoczna ---

  var consolePos = null, consoleId = '', consoleTimer = 0, consoleBusy = false, CONSOLE_LINES = 1500;
  var consoleColor = null;  // kolor z ostatniego kodu ANSI; obowiązuje też w następnych liniach

  // Direwolf koloruje kodami ANSI, np. ESC[0;32m; resztę kodów (tło, czyszczenie ekranu) pomijamy
  function consoleLine(line) {
    var row = el('div'), parts = line.split(/\x1b\[([0-9;]*[A-Za-z])/);
    parts.forEach(function (part, i) {
      if (i % 2) {
        if (part.slice(-1) !== 'm') return;
        var codes = part.slice(0, -1).split(';');
        if (codes[0] === '38' && codes[1] === '2') {  // Direwolf 1.6+: kolor jako RGB
          consoleColor = 'c' + (30 + (codes[2] > 127 ? 1 : 0) + (codes[3] > 127 ? 2 : 0) + (codes[4] > 127 ? 4 : 0));
        } else if (codes[0] !== '48') {  // 48 to tło
          codes.forEach(function (n) { if (/^3[0-7]$/.test(n)) consoleColor = 'c' + n; });
        }
      } else if (part) {
        // bez kolorów w logu (direwolf -t 0) wyróżniamy tylko nadane ramki
        row.appendChild(el('span', consoleColor || (/^\[\d[HL]\]/.test(part) ? 'c35' : ''), part));
      }
    });
    return row;
  }
  function readConsole(opened) {
    clearTimeout(consoleTimer);
    if (consoleBusy || tab !== 'console' || document.hidden) return;
    consoleBusy = true;
    var view = $('tab-console'), box = $('console');
    // przewinięte w górę zostaje na miejscu, na dole idzie za nowymi liniami
    var follow = opened === true || view.scrollHeight - view.scrollTop - view.clientHeight < 30;
    if (opened === true && !box.firstChild) box.appendChild(spin('Wczytuję konsolę'));
    var query = consolePos === null ? '' : '?od=' + consolePos + '&plik=' + consoleId;
    api('/api/console' + query).then(function (data) {
      consoleBusy = false;
      consolePos = data.exists ? data.pos : null;
      consoleId = data.id;
      if (data.reset) consoleColor = null;
      if (data.reset || box.querySelector('.empty')) box.textContent = '';
      var part = document.createDocumentFragment();
      data.lines.forEach(function (line) { part.appendChild(consoleLine(line)); });
      box.appendChild(part);
      while (box.childNodes.length > CONSOLE_LINES) box.removeChild(box.firstChild);
      $('console-info').textContent = data.exists ? 'Direwolf, ostatni wpis: ' + stamp(data.time) + (consoleColor || !box.firstChild ? '' : ' · log bez kolorów')
        : 'Brak pliku ' + data.path + '. Pojawi się, gdy Direwolfa uruchomi skrypt aprs-start.';
      if (follow) view.scrollTop = view.scrollHeight;
      consoleTimer = setTimeout(readConsole, 2000);
    }, function () {
      consoleBusy = false;
      consoleTimer = setTimeout(readConsole, 5000);
    });
  }
  document.addEventListener('visibilitychange', function () { readConsole(); });

  // --- odświeżanie: zmiany zbieramy i rysujemy najwyżej raz na klatkę ---

  function schedule() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(flush);
  }
  // Ramki z sieci mogą napływać po kilkadziesiąt na sekundę, więc rysujemy je zbiorczo
  var soon = 0;
  function scheduleSoon() {
    if (!soon) soon = setTimeout(function () { soon = 0; schedule(); }, 500);
  }
  var listDrawn = 0, listTimer = 0;
  function flush() {
    scheduled = false;
    var changed = dirty.map;
    dirty.map = {};
    Object.keys(changed).forEach(function (n) { drawStation(n, changed[n] === 2); });
    if (Object.keys(changed).length) drawDots();
    if (selected && changed[selected] === 2) drawDetails();
    if (!dirty.list && !dirty.frames) return;
    var wait = 700 - (Date.now() - listDrawn);
    if (wait > 0) {
      if (!listTimer) listTimer = setTimeout(function () { listTimer = 0; schedule(); }, wait);
      return;
    }
    listDrawn = Date.now();
    if (dirty.list) { drawList(); drawWeather(); drawTelemetry(); }
    if (dirty.frames) drawFrames();
    dirty.list = dirty.frames = false;
  }
  function redrawAll() {
    Object.keys(stations).forEach(function (n) { dirty.map[n] = dirty.map[n] || 1; });
    schedule();
  }
  function refresh() { if (tab === 'spammers') readSpammers(); drawAbout(); dirty.list = true; drawBeacon(); drawChats(); drawBulletins(); redrawAll(); }
  setInterval(refresh, 30000);

  // --- połączenie z programem ---

  function setLink(source, state) {
    var b = $('link-' + source);
    b.className = 'link ' + state.state;
    b.title = b.textContent + ': ' + state.text;  // w małym oknie zostaje sama lampka, nazwę daje dymek
    b.setAttribute('aria-label', b.title);
    if (source === 'mail') {
      b.hidden = state.state === 'wylaczono';
      $('mail-state').textContent = state.text;
    }
  }
  function addFrame(f) {
    if (!frameShown(f)) return;
    frames.unshift(f);
    if (tab !== 'frames' && frames.length > LIST_LIMIT) {
      frames.length = LIST_LIMIT;
      framesEnd = false;
      framesNext = frames[LIST_LIMIT - 1].id;
    }
    dirty.frames = true;
    scheduleSoon();
  }
  function removeStation(name) {
    delete stations[name];
    dropTrack(name);
    delete tracks[name];
    dirty.map[name] = 1;
    dirty.list = true;
    schedule();
  }
  var pasek = window.Pasek({
    stations: function () { return stations; }, config: function () { return config; }, beacon: function () { return beaconState; }, version: function () { return version; },
    now: now, ago: ago, distance: distance, kmText: kmText, openBeacon: openBeaconDialog, openAbout: function () { openSettings('set-about'); },
    select: function (name) { select(name, true); }
  });
  var zapytania = window.Zapytania({ config: function () { return config; }, api: api, el: el, clock: clock });
  var events = null, closing = false, quiet = false;
  var dzwieki = window.Dzwieki({ config: function () { return config; } });
  function connect() {
    var es = events = new EventSource('/api/events');
    var early = [];  // zdarzenia, które wyprzedziły migawkę
    var handlers = {
      station: function (s) { stations[s.name] = s; dirty.map[s.name] = 2; dirty.list = true; scheduleSoon(); },
      gone: removeStation,
      frame: function (f) { dzwieki.play(f.source === 'nadane' ? 'nadawanie' : 'pakiet'); pasek.frame(f); addFrame(f); radiate(f); zapytania.frame(f); },
      incoming: function () { dzwieki.play('wiadomosc'); },
      beacon: function (b) { beaconState = b; drawBeacon(); },
      bulletins: drawBulletins,
      chat: function (c) { chats[c.peer] = c; drawChats(); if (c.peer === chatPeer) markRead(); },
      'chat-gone': function (peer) {
        delete chats[peer];
        if (peer === chatPeer) { chatRows = []; drawMessages(); }
        drawChats();
      },
      'chat-cleared': function (peer) { if (peer === chatPeer) { chatRows = []; pictures = {}; drawMessages(); } },
      'frames-cleared': function (name) {
        framesAsk++;
        frames = name ? frames.filter(function (f) { return f.name !== name; }) : [];
        framesBusy = false;
        framesEnd = true;
        framesNext = null;
        framesUnseen = 0;
        $('frames').textContent = '';
        dirty.frames = true;
        drawFrames();
        drawFramesInfo();
        if (tab === 'station' && (!name || name === selected)) drawDetails([]);
      },
      message: function (m) {
        if (m.peer !== chatPeer) return;
        var i = chatRows.findIndex(function (r) { return r.id === m.id; });
        if (i < 0) chatRows.push(m); else chatRows[i] = m;
        drawMessages();
      },
      link: function (l) { setLink(l.source, l); },
      blocked: function (list) {
        config.blocked = list;  // listy pobieramy od nowa, już bez zablokowanych
        quiet = true;
        frames = [];
        $('frames').textContent = '';
        es.close();
        connect();
      },
      remote: drawRemote,
      config: function (c) { useConfig(c, !formDirty); dzwieki.redraw(); zapytania.redraw(); }
    };
    Object.keys(handlers).forEach(function (kind) {
      es.addEventListener(kind, function (e) {
        var data = JSON.parse(e.data);
        if (early) early.push([kind, data]); else handlers[kind](data);
      });
    });
    es.onopen = function () {
      early = early || [];
      api('/api/state').then(function (state) {
        $('lost').hidden = true;
        clockShift = state.now - Date.now() / 1000;
        var fresh = {};
        state.stations.forEach(function (s) { fresh[s.name] = s; });
        Object.keys(stations).forEach(function (n) { if (!fresh[n]) removeStation(n); });
        stations = fresh;
        var at = frames.length ? state.frames.findIndex(function (f) { return f.id === frames[0].id; }) : -1;
        if (at < 0) {
          framesAsk++;
          framesBusy = false;
          framesEnd = state.frames.length < LIST_LIMIT;
          framesNext = framesEnd ? null : state.frames[state.frames.length - 1].id;
        }
        frames = at < 0 ? state.frames.filter(frameShown) : state.frames.slice(0, at).filter(frameShown).concat(frames);
        dirty.frames = true;
        Object.keys(state.links).forEach(function (k) { setLink(k, state.links[k]); });
        if (version && version !== state.version) location.reload();
        version = state.version;
        mode = state.mode;
        drawRemote(state.remote);
        toldView = '';  // serwer mógł ruszyć od nowa
        tellView();
        chats = {};
        state.chats.forEach(function (c) { chats[c.peer] = c; });
        beaconState = state.beacon;
        bulletins = state.bulletins;
        if (chatPeer) loadChat();
        var first = !config, firstVisit = !localStorage.getItem('widok');
        config = state.config;
        setMapState(state.map);
        useConfig(config, first || !formDirty, quiet);
        dzwieki.redraw();
        quiet = false;
        if (first && firstVisit && config.lat !== null) map.setView([config.lat, config.lon], 10);
        if (first) restorePlace();
        if (first && !config.call) openSettings('set-stacja');
        var seen = {}, waiting = early;
        frames.forEach(function (f) { seen[f.id] = 1; });
        early = null;
        pasek.seed(state.frames);
        waiting.forEach(function (e) { if (e[0] !== 'frame' || !seen[e[1].id]) handlers[e[0]](e[1]); });
      }, function () { es.onerror(); });
    };
    es.onerror = function () {
      if (closing) return;
      $('lost').hidden = false;
      early = [];
      if (es.readyState === 2) setTimeout(connect, 3000);
    };
  }

  document.querySelector('nav').onclick = function (e) {
    var b = e.target.closest('button');
    if (b) openTab(b.dataset.tab);
  };
  ['stations', 'weather', 'telemetry', 'frames'].forEach(function (id) {
    $(id).onclick = function (e) {
      var b = e.target.closest('button');
      if (!b) return;
      if (b.classList.contains('write')) openChat(b.dataset.name); else select(b.dataset.name, true);
    };
  });
  [['radio', 'set-direwolf'], ['aprsis', 'set-aprsis'], ['mail', 'set-maile']].forEach(function (l) { $('link-' + l[0]).onclick = function () { openSettings(l[1]); }; });
  function setSort(near) {
    sortNear = near;
    $('sort-near').setAttribute('aria-pressed', near);
    $('sort-time').setAttribute('aria-pressed', !near);
  }
  setSort(sortNear);
  ['sort-time', 'sort-near'].forEach(function (id) {
    $(id).onclick = function () {
      setSort(id === 'sort-near');
      localStorage.setItem('kolejnosc', sortNear ? 'blisko' : '');
      $('tab-stations').scrollTop = 0;
      refresh();
    };
  });
  var unchecked = (localStorage.getItem('filtry') || '').split(',');
  ['show-radio', 'show-aprsis', 'show-tracks'].forEach(function (id, i, all) {
    $(id).checked = unchecked.indexOf(id) < 0;
    $(id).onchange = function () {
      localStorage.setItem('filtry', all.filter(function (x) { return !$(x).checked; }).join(','));
      refresh();
    };
  });
  $('search').oninput = function () { if (tab !== 'stations' && tab !== 'weather' && tab !== 'telemetry') openTab('stations'); dirty.list = true; schedule(); };
  openTab('stations');
  connect();
}());
