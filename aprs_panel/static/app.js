'use strict';
(function () {
  var OLD = 3600, LIST_LIMIT = 200, KIND = { wiadomosc: 'wiadomość' };
  var $ = function (id) { return document.getElementById(id); };
  var stations = {}, markers = {}, tracks = {}, frames = [], config = null, mapState = {}, clockShift = 0;
  var selected = null, tab = 'stations', baseLayer = null, baseKey = '', ownMarker = null, picking = false, area = null;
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
  function api(path, data) {
    var options = data === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
    };
    return fetch(path, options).then(function (r) {
      return r.json().then(function (body) {
        if (!r.ok) throw new Error(body.error);
        return body;
      });
    });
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

  // --- mapa ---

  var view = {};
  try { view = JSON.parse(localStorage.getItem('widok')) || {}; } catch (e) { /* brak zapisanego widoku */ }
  var map = L.map('map', { zoomControl: false, maxZoom: 18, minZoom: 3, preferCanvas: true })
    .setView([view.lat || 52.1, view.lon || 19.4], view.zoom || 6);
  L.control.zoom({ position: 'topleft', zoomInTitle: 'Przybliż', zoomOutTitle: 'Oddal' }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  map.attributionControl.setPrefix(false);
  map.on('moveend', function () {
    var c = map.getCenter();
    localStorage.setItem('widok', JSON.stringify({ lat: c.lat, lon: c.lng, zoom: map.getZoom() }));
    $('map').classList.toggle('far', map.getZoom() < 9);
    area = null;
    redrawAll();
  });
  $('map').classList.toggle('far', map.getZoom() < 9);

  function setBase() {
    var offline = config.map === 'offline', dark = config.theme === 'ciemny';
    var key = [config.map, config.theme, offline ? mapState.version : ''].join('|');
    document.documentElement.classList.toggle('dark', dark);
    showNotice();
    if (key === baseKey) return;
    baseKey = key;
    if (baseLayer) map.removeLayer(baseLayer);
    baseLayer = null;
    if (offline && mapState.version) {
      baseLayer = protomapsL.leafletLayer({
        url: location.origin + '/map.pmtiles?v=' + mapState.version, flavor: dark ? 'dark' : 'light', lang: 'pl', maxDataZoom: mapState.zoom || 14,
        attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://protomaps.com">Protomaps</a>',
        updateWhenZooming: false, keepBuffer: 3
      });
    } else if (!offline) {
      baseLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 18, keepBuffer: 3, updateWhenZooming: false,
        attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>'
      });
    }
    if (baseLayer) baseLayer.addTo(map);
  }

  function gb(n) { return (n / 1e9).toFixed(2).replace('.', ',') + ' GB'; }
  function showNotice() {
    var m = mapState, need = config.map === 'offline' && !m.size;
    $('notice').hidden = !need;
    $('notice-bar').hidden = !m.total;
    if (m.total) $('notice-bar').value = m.done / m.total;
    var text = m.running && m.total ? m.message + ': ' + gb(m.done) + ' z ' + gb(m.total) : m.message;
    $('notice-text').textContent = text || 'Cała Polska z ulicami to jeden plik, około 1,5 GB. Pobiera się go raz, potem mapa działa bez internetu.';
    $('map-get').hidden = m.running;
    $('map-get').textContent = m.partial ? 'Pobieraj dalej' : 'Pobierz mapę Polski';
    $('map-stop').hidden = !m.running;
    $('map-info').textContent = m.running ? text : (m.message && !need ? m.message + '. ' : '') +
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
    lines.forEach(function (t) { box.appendChild(el('div', '', t)); });
    if (s.path) box.appendChild(el('code', 'raw', s.path));
    return box;
  }

  function drawStation(name, fresh) {
    var s = stations[name], m = markers[name];
    if (!s || s.lat === undefined || !shown(s)) {
      if (m) { map.removeLayer(m); delete markers[name]; }
      dropTrack(name);
      return;
    }
    growTrack(s);
    if (!area) area = map.getBounds().pad(0.3);
    if (!area.contains([s.lat, s.lon])) {  // ikony spoza ekranu tylko spowalniałyby mapę
      if (m) { map.removeLayer(m); delete markers[name]; }
      return;
    }
    var look = s.symbol + (isRadio(s) ? 'r' : 'n');
    if (!m) {
      m = markers[name] = L.marker([s.lat, s.lon], { keyboard: false });
      m.bindTooltip(function () { return tip(stations[name]); }, { direction: 'top', offset: [0, -10] });
      m.on('click', function () { select(name); });
    } else {
      m.setLatLng([s.lat, s.lon]);
    }
    if (m.look !== look) {
      m.look = look;
      var html = el('div');
      html.appendChild(symbol(s.symbol));
      html.appendChild(el('span', 'call', s.name));
      m.setIcon(L.divIcon({ className: 'mark' + (isRadio(s) ? '' : ' net'), iconSize: [24, 24], html: html }));
    }
    if (!map.hasLayer(m)) m.addTo(map);
    var node = m.getElement();
    node.classList.toggle('old', now() - s.ts > OLD);
    if (fresh) {
      node.classList.remove('new');
      void node.offsetWidth;
      node.classList.add('new');
    }
  }
  function growTrack(s) {
    var t = tracks[s.name], last = t && t.points[t.points.length - 1];
    if (!t) t = tracks[s.name] = { points: [], line: null };
    if (!last || last[0] !== s.lat || last[1] !== s.lon) t.points.push([s.lat, s.lon]);
    if (t.points.length > 500) t.points.shift();
    var want = t.points.length > 1 && ($('show-tracks').checked || s.name === selected);
    if (want && !t.line) t.line = L.polyline(t.points, { interactive: false }).addTo(map);
    else if (want) t.line.setLatLngs(t.points);
    else if (t.line) { map.removeLayer(t.line); t.line = null; }
    if (t.line) t.line.setStyle(s.name === selected ? { color: '#e8590c', weight: 4, opacity: 1 } : { color: isRadio(s) ? '#0b7a75' : '#6a4fb3', weight: 2.5, opacity: .7 });
  }
  function dropTrack(name) {
    if (tracks[name] && tracks[name].line) { map.removeLayer(tracks[name].line); tracks[name].line = null; }
  }

  function drawOwn() {
    if (ownMarker) map.removeLayer(ownMarker);
    ownMarker = null;
    if (config.lat === null) return;
    ownMarker = L.marker([config.lat, config.lon], {
      icon: L.divIcon({ className: 'own-pos', iconSize: [16, 16] }), interactive: false, zIndexOffset: -1000
    }).addTo(map);
  }

  // --- panel ---

  function openTab(name) {
    tab = name;
    ['stations', 'station', 'frames', 'settings'].forEach(function (t) { $('tab-' + t).hidden = t !== name; });
    document.querySelectorAll('nav button').forEach(function (b) {
      b.setAttribute('aria-selected', b.dataset.tab === name || (name === 'station' && b.dataset.tab === 'stations'));
    });
    dirty.list = dirty.frames = true;
    schedule();
  }

  function drawList() {
    var find = $('search').value.trim().toUpperCase(), all = Object.keys(stations).map(function (k) { return stations[k]; });
    $('count').textContent = all.length;
    if (tab !== 'stations') return;
    var list = all.filter(function (s) { return shown(s) && (!find || s.name.toUpperCase().indexOf(find) >= 0); });
    list.sort(function (a, b) { return b.ts - a.ts; });
    var box = document.createDocumentFragment();
    list.slice(0, LIST_LIMIT).forEach(function (s) {
      var li = el('li'), b = el('button'), d = distance(s);
      b.dataset.name = s.name;
      b.appendChild(symbol(s.symbol));
      b.appendChild(el('span', 'name ' + (isRadio(s) ? 'radio' : 'aprsis'), s.name));
      b.appendChild(el('small', '', (d ? kmText(d.km) + ', ' : '') + ago(s.ts)));
      b.appendChild(el('small', 'note', s.weather ? weatherText(s.weather) : motionText(s) || s.comment || s.status || (s.lat === undefined ? 'bez pozycji' : '')));
      li.appendChild(b);
      box.appendChild(li);
    });
    $('stations').textContent = '';
    $('stations').appendChild(box);
    $('stations-empty').hidden = list.length > 0;
    $('stations-empty').textContent = all.length ? 'Żadna stacja nie pasuje.' : 'Czekam na pierwszą stację.';
  }

  function drawFrames() {
    if (tab !== 'frames') return;
    var box = document.createDocumentFragment();
    frames.forEach(function (f) {
      if (!f.node) {
        f.node = el('li');
        var b = el('button', f.source, f.name);
        b.dataset.name = f.name;
        f.node.appendChild(b);
        f.node.appendChild(el('small', '', '  ' + clock(f.ts) + ', ' + (KIND[f.kind] || f.kind) + (f.source === 'aprsis' ? ', internet' : '') + (f.repeated ? ', powtórka' : '')));
        f.node.appendChild(el('code', '', f.raw));
      }
      box.appendChild(f.node);
    });
    $('frames').textContent = '';
    $('frames').appendChild(box);
    $('frames-empty').hidden = frames.length > 0;
  }

  function select(name, pan) {
    var before = selected;
    selected = name;
    [before, name].forEach(function (n) { if (n && stations[n]) dirty.map[n] = dirty.map[n] || 1; });
    openTab('station');
    drawDetails();
    var s = stations[name];
    if (pan && s && s.lat !== undefined) map.setView([s.lat, s.lon], Math.max(map.getZoom(), 12));
    api('/api/station/' + encodeURIComponent(name)).then(function (data) {
      if (selected !== name) return;
      if (data.track.length) {
        dropTrack(name);
        tracks[name] = { points: data.track.map(function (p) { return [p[1], p[2]]; }), line: null };
        dirty.map[name] = 1;
        schedule();
      }
      drawDetails(data.frames);
    }, function () {});
  }

  function drawDetails(rows) {
    var s = stations[selected], box = $('tab-station'), old = box.querySelector('.rows');
    box.textContent = '';
    var back = el('button', '', 'Wszystkie stacje');
    back.onclick = function () {
      var was = selected;
      selected = null;
      if (was) dirty.map[was] = 1;
      openTab('stations');
    };
    box.appendChild(back);
    if (!s) { box.appendChild(el('p', 'empty', 'Tej stacji już nie ma na liście.')); return; }
    var h = el('h2');
    h.appendChild(symbol(s.symbol));
    h.appendChild(el('span', '', s.name));
    box.appendChild(h);
    box.appendChild(el('p', '', ago(s.ts) + ', ' + howHeard(s)));
    var dl = el('dl'), d = distance(s);
    function row(label, value) { if (value) { dl.appendChild(el('dt', '', label)); dl.appendChild(el('dd', '', value)); } }
    row('Opis', s.comment);
    row('Status', s.status);
    row('Odległość', d && kmText(d.km) + ', azymut ' + d.bearing + '°');
    row('Pozycja', s.lat !== undefined && s.lat.toFixed(5) + ', ' + s.lon.toFixed(5));
    row('Ruch', motionText(s));
    row('Wysokość', s.altitude && s.altitude + ' m n.p.m.');
    row('Pogoda', s.weather && weatherText(s.weather));
    row('Ścieżka', s.path);
    row('Nadaje', s.sender !== s.name && s.sender);
    row('Ramki', String(s.count));
    box.appendChild(dl);
    if (s.lat !== undefined) {
      var show = el('button', '', 'Pokaż na mapie');
      show.style.marginTop = '12px';
      show.onclick = function () { map.setView([s.lat, s.lon], Math.max(map.getZoom(), 13)); };
      box.appendChild(show);
    }
    if (rows) {
      old = el('div', 'rows');
      old.appendChild(el('h3', '', 'Ostatnie ramki'));
      rows.forEach(function (f) { old.appendChild(el('code', 'raw', clock(f.ts) + '  ' + f.raw)); });
    }
    if (old) box.appendChild(old);
  }

  // --- ustawienia ---

  function field(name) { return $('tab-settings').elements[name]; }
  function fillSettings() {
    ['call', 'lat', 'lon', 'map', 'theme', 'station_hours'].forEach(function (k) { field(k).value = config[k] === null ? '' : config[k]; });
    ['direwolf', 'aprsis'].forEach(function (g) {
      Object.keys(config[g]).forEach(function (k) {
        var f = field(g + '.' + k);
        if (f.type === 'checkbox') f.checked = config[g][k]; else f.value = config[g][k];
      });
    });
  }
  function readSettings() {
    function coord(name) { var v = field(name).value.trim().replace(',', '.'); return v === '' ? null : v; }
    var out = { call: field('call').value, lat: coord('lat'), lon: coord('lon'), map: field('map').value, theme: field('theme').value, station_hours: field('station_hours').value };
    ['direwolf', 'aprsis'].forEach(function (g) {
      out[g] = {};
      Object.keys(config[g]).forEach(function (k) { var f = field(g + '.' + k); out[g][k] = f.type === 'checkbox' ? f.checked : f.value.trim(); });
    });
    return out;
  }
  function useConfig(c, fill) {
    config = c;
    $('own').textContent = c.call || 'APRS';
    if (fill) fillSettings();
    setBase();
    drawOwn();
    refresh();
  }
  function saveConfig(data) {
    return api('/api/config', data).then(function (c) {
      useConfig(c, true);
      $('saved').className = '';
      $('saved').textContent = 'Zapisano';
      setTimeout(function () { $('saved').textContent = ''; }, 3000);
    }, function (e) {
      $('saved').className = 'bad';
      $('saved').textContent = e.message;
    });
  }
  $('tab-settings').onsubmit = function (e) { e.preventDefault(); saveConfig(readSettings()); };
  field('direwolf.type').onchange = function () {
    var port = field('direwolf.port');
    if (port.value === '8000' || port.value === '8001') port.value = this.value === 'kiss' ? '8001' : '8000';
  };
  function pick(on) {
    picking = on;
    $('pick').hidden = !on;
    document.body.classList.toggle('picking', on);
  }
  $('pick-start').onclick = function () { pick(true); };
  $('pick-cancel').onclick = function () { pick(false); };
  map.on('click', function (e) {
    if (!picking) return;
    pick(false);
    var p = e.latlng.wrap();
    field('lat').value = p.lat.toFixed(5);
    field('lon').value = p.lng.toFixed(5);
    $('saved').className = '';
    $('saved').textContent = 'Kliknij „Zapisz”, żeby zachować pozycję';
  });
  $('map-get').onclick = mapStart;
  $('map-stop').onclick = mapStop;
  $('map-update').onclick = function () { (mapState.running ? mapStop : mapStart)(); };
  $('map-online').onclick = function () { saveConfig(Object.assign({}, config, { map: 'online' })); };

  // --- odświeżanie: zmiany zbieramy i rysujemy najwyżej raz na klatkę ---

  function schedule() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(flush);
  }
  var listDrawn = 0;
  function flush() {
    scheduled = false;
    var changed = dirty.map;
    dirty.map = {};
    Object.keys(changed).forEach(function (n) { drawStation(n, changed[n] === 2); });
    if (selected && changed[selected] === 2) drawDetails();
    if (!dirty.list && !dirty.frames) return;
    var wait = 500 - (Date.now() - listDrawn);
    if (wait > 0) { setTimeout(schedule, wait); return; }
    listDrawn = Date.now();
    if (dirty.list) drawList();
    if (dirty.frames) drawFrames();
    dirty.list = dirty.frames = false;
  }
  function redrawAll() {
    Object.keys(stations).forEach(function (n) { dirty.map[n] = dirty.map[n] || 1; });
    schedule();
  }
  function refresh() { dirty.list = true; redrawAll(); }
  setInterval(refresh, 30000);

  // --- połączenie z programem ---

  function setLink(source, state) {
    var b = $('link-' + source);
    b.className = 'link ' + state.state;
    b.title = state.text;
    b.setAttribute('aria-label', b.textContent + ': ' + state.text);
  }
  function addFrame(f) {
    frames.unshift(f);
    if (frames.length > LIST_LIMIT) frames.length = LIST_LIMIT;
    dirty.frames = true;
    schedule();
  }
  function removeStation(name) {
    delete stations[name];
    dropTrack(name);
    delete tracks[name];
    dirty.map[name] = 1;
    dirty.list = true;
    schedule();
  }
  function connect() {
    var es = new EventSource('/api/events');
    var early = [];  // zdarzenia, które wyprzedziły migawkę
    var handlers = {
      station: function (s) { stations[s.name] = s; dirty.map[s.name] = 2; dirty.list = true; schedule(); },
      gone: removeStation,
      frame: addFrame,
      link: function (l) { setLink(l.source, l); },
      config: function (c) { useConfig(c, tab !== 'settings'); }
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
        frames = state.frames;
        dirty.frames = true;
        Object.keys(state.links).forEach(function (k) { setLink(k, state.links[k]); });
        var first = !config, firstVisit = !localStorage.getItem('widok');
        config = state.config;
        setMapState(state.map);
        useConfig(config, first);
        if (first && firstVisit && config.lat !== null) map.setView([config.lat, config.lon], 10);
        if (first && !config.call) openTab('settings');
        var seen = {}, waiting = early;
        frames.forEach(function (f) { seen[f.id] = 1; });
        early = null;
        waiting.forEach(function (e) { if (e[0] !== 'frame' || !seen[e[1].id]) handlers[e[0]](e[1]); });
      }, function () { es.onerror(); });
    };
    es.onerror = function () {
      $('lost').hidden = false;
      early = [];
      if (es.readyState === 2) setTimeout(connect, 3000);
    };
  }

  document.querySelector('nav').onclick = function (e) {
    var b = e.target.closest('button');
    if (b) openTab(b.dataset.tab);
  };
  ['stations', 'frames'].forEach(function (id) {
    $(id).onclick = function (e) {
      var b = e.target.closest('button');
      if (b) select(b.dataset.name, true);
    };
  });
  ['radio', 'aprsis'].forEach(function (s) { $('link-' + s).onclick = function () { openTab('settings'); }; });
  ['show-radio', 'show-aprsis', 'show-tracks'].forEach(function (id) { $(id).onchange = refresh; });
  $('search').oninput = function () { if (tab !== 'stations') openTab('stations'); dirty.list = true; schedule(); };
  openTab('stations');
  connect();
}());
