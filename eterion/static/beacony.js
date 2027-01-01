'use strict';
// Lista beaconów w zakładce „Beacony” i okienko jednego z nich, z mapką. Program zapisuje zawsze całą listę.
window.Beacony = function (app) {
  var $ = Pomoc.$, el = Pomoc.el, api = Pomoc.api, cross = Pomoc.cross, symbol = Pomoc.symbol, twice = Pomoc.twice;
  var dialog = $('beacon-dialog'), form = dialog.firstElementChild, fields = form.elements, status = form.querySelector('[role=status]');
  var small = null, marker = null, at = null, edited = -1;  // edited: numer z listy, -1 to nowy
  // znak: do kiedy przy nim napis „Wysłano” (sent) albo odliczanie po kliknięciu za wcześnie (wait)
  var notes = {};

  function list() { return (app.config() && app.config().beacons || []).slice(); }
  function save(items) { return api('/api/beacons', { beacons: items }).then(app.saved); }
  function failed(e) { $('beacons-state').textContent = Jezyk.t(e.message); }
  function ways(b) {
    return [b.radio ? Jezyk.t('eter') : '', b.net ? Jezyk.t('net') : ''].filter(Boolean).join(', ');
  }

  function row(b, i) {
    var li = el('li'), on = li.appendChild(el('input', 'on')), open = li.appendChild(el('button')), send = li.appendChild(el('button', 'send main'));
    var frames = li.appendChild(el('button', 'pakiety'));
    if (b['default']) {
      var mark = li.insertBefore(el('span', 'domyslny', '✓'), send);
      mark.title = Jezyk.t('Domyślny') + ': ' + Jezyk.t('Ten beacon nadaje przycisk na górnej belce');
      mark.setAttribute('aria-label', mark.title);
    }
    li.appendChild(cross('beacon ' + b.call, Jezyk.t('Usuń beacon') + ': ' + b.call, function () {
      var items = list();
      items.splice(i, 1);
      save(items).catch(failed);
    }));
    on.type = 'checkbox';
    on.checked = b.enabled;
    on.title = Jezyk.t(b.enabled ? 'Włączony – wyłącz' : 'Wyłączony – włącz');
    on.setAttribute('aria-label', Jezyk.t('Włączony') + ': ' + b.call);
    on.onchange = function () {
      var items = list();
      items[i] = JSON.parse(JSON.stringify(b));
      items[i].enabled = on.checked;
      save(items).catch(function (e) { on.checked = !on.checked; failed(e); });
    };
    frames.type = 'button';
    frames.title = Jezyk.t('Pakiety');
    frames.setAttribute('aria-label', Jezyk.t('Pakiety') + ': ' + b.call);
    frames.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-z-frames"/></svg>';
    frames.onclick = function () { app.packets('/api/beacon-frames/' + encodeURIComponent(b.call)); };
    open.type = 'button';
    open.appendChild(symbol(b.symbol));
    var text = open.appendChild(el('span', 'text'));
    var name = text.appendChild(el('b', '', b.call));
    var note = name.appendChild(el('em')), timer = 0;
    var about = [b.comment, Jezyk.t('interwał: {0}min').replace('{0}', b.minutes), ways(b) || Jezyk.t('wyłączony')];
    text.appendChild(el('small', '', about.filter(Boolean).join(' · ')));
    open.onclick = function () { show(i); };
    send.type = 'button';
    send.title = Jezyk.t('Nadaj teraz');
    send.setAttribute('aria-label', Jezyk.t('Nadaj teraz') + ': ' + b.call);
    send.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-piorun"/></svg>';
    function paint() {
      var n = notes[b.call] || {}, left = Math.ceil(((n.wait || 0) - Date.now()) / 1000);
      note.textContent = left > 0 ? Jezyk.t('Nowy za {0} s').replace('{0}', left) : n.sent > Date.now() ? Jezyk.t('Wysłano') : '';
      clearTimeout(timer);
      if (note.textContent) timer = setTimeout(function () { if (document.contains(note)) paint(); }, 1000);
    }
    send.onclick = function () {
      send.disabled = true;
      $('beacons-state').textContent = '';
      api('/api/beacon', { call: b.call }).then(function () {
        send.disabled = false;
        notes[b.call] = { sent: Date.now() + 5000 };
        Pomoc.redBolt(send);
        paint();
      }, function (e) {
        var wait = /można znów nadać za (\d+) s/.exec(e.message);
        send.disabled = false;
        if (wait) notes[b.call] = { wait: Date.now() + wait[1] * 1000 };
        else failed(e);
        paint();
      });
    };
    paint();
    return li;
  }
  function draw() {
    var box = $('beacons'), items = list();
    box.textContent = '';
    items.forEach(function (b, i) { box.appendChild(row(b, i)); });
    note(items.length ? '' : 'Nie ma żadnego beacona');
    gps.update(items);
  }
  var gps = window.Lokalizacja({ note: note });
  // napis pod listą; `warn` wyróżnia go kolorem, a każde następne odrysowanie listy to zdejmuje
  function note(text, warn) {
    $('beacons-state').textContent = text && Jezyk.t(text);
    $('beacons-state').classList.toggle('uwaga', !!warn);
  }

  // --- okienko ---

  function place(lat, lon) {
    at = { lat: lat, lon: lon };
    $('beacon-place').textContent = lat.toFixed(5) + ', ' + lon.toFixed(5);
    if (marker) small.map.removeLayer(marker);
    var icon = small.G.divIcon({ className: 'beacon-mark', iconSize: [24, 24], html: symbol(fields.symbol.value) });
    marker = small.G.marker([lat, lon], { icon: icon, keyboard: false, interactive: false }).addTo(small.map);
  }
  // mapka powstaje przy otwarciu okienka, gdy ma już wymiary, i znika razem z nim
  function showMap(lat, lon) {
    dropMap();
    small = app.miniMap('beacon-map', lat, lon, 12);
    small.map.on('click', function (e) { place(e.latlng.lat, e.latlng.lng); });
    place(lat, lon);
  }
  function dropMap() {
    if (small) small.map.remove();
    small = marker = null;
  }

  var icons = Ikony.picker($('beacon-symbol-list'), $('beacon-symbol-now'), function (code) {
    fields.symbol.value = code;
    if (small) place(at.lat, at.lon);
  });
  $('beacon-symbols').ontoggle = icons.build;

  // własny znak, z dowolnym SSID, korzysta z passcode z sekcji APRS-IS, więc pole jest tylko przy innym znaku
  function foreign() {
    var call = app.getCall(fields.call, fields.ssid).toUpperCase().split('-')[0];
    return !!call && call !== app.config().call.split('-')[0];
  }
  function showFields() {
    $('beacon-passcode').hidden = !foreign() || !fields.net.checked;
    // depesze na znak stacji przychodzą zawsze
    $('beacon-messages').hidden = $('beacon-answer').hidden = app.getCall(fields.call, fields.ssid).toUpperCase() === app.config().call;
  }
  // telefon podaje stronie pozycję tylko po https; ten sam port przyjmuje jedno i drugie
  function gpsNote(text, link) {
    var box = $('beacon-gps-note');
    box.textContent = text && Jezyk.t(text);
    if (link) {
      box.appendChild(document.createTextNode(' '));
      box.appendChild(el('a', '', Jezyk.t('Otwórz przez https'))).href = 'https://' + location.host + '/';
    }
  }
  fields.gps.onchange = function () {
    gpsNote('');
    if (!fields.gps.checked) return;
    if (!window.isSecureContext || !navigator.geolocation) {
      fields.gps.checked = false;
      gpsNote('Przeglądarka podaje lokalizację tylko stronie otwartej przez https', !window.isSecureContext);
      return;
    }
    gpsNote('Czekam na lokalizację…');
    var shown = small;
    gps.once(function (lat, lon) {
      if (!small || small !== shown || !fields.gps.checked) return;
      gpsNote('');
      place(lat, lon);
      small.map.setView([lat, lon]);
    }, function () { if (small && small === shown && fields.gps.checked) gpsNote('Przeglądarka nie podała lokalizacji. Sprawdź, czy ma na to zgodę'); });
  };
  function show(i) {
    var config = app.config(), items = list(), base = config.call.split('-')[0];
    var taken = items.some(function (x) { return x.call === config.call; });  // nowy dostaje znak stacji, jeżeli jest wolny
    var b = items[i] || { call: taken ? base : config.call, symbol: '/-', comment: '', path: config.path,
      minutes: 30, radio: true, net: true, enabled: true, messages: true, answer: true, lat: config.lat, lon: config.lon };
    edited = i;
    form.reset();
    app.setCall(fields.call, fields.ssid, b.call);
    ['comment', 'path', 'minutes', 'symbol'].forEach(function (k) { fields[k].value = b[k]; });
    ['radio', 'net', 'enabled', 'messages', 'answer', 'default'].forEach(function (k) { fields[k].checked = !!b[k]; });
    fields.passcode.value = b.passcode || '';
    fields.gps.checked = b.gps === gps.id;
    gpsNote(b.gps && b.gps !== gps.id ? 'Lokalizację podaje teraz inne urządzenie. Zaznacz, żeby podawało ją to' : '');
    showFields();
    icons.show(b.symbol);
    $('beacon-symbols').open = false;
    $('beacon-delete').hidden = i < 0;
    $('beacon-dialog-title').textContent = Jezyk.t(i < 0 ? 'Utwórz nowy beacon' : 'Beacon');
    status.textContent = '';
    dialog.hidden = false;
    form.scrollTop = 0;
    showMap(b.lat === null ? 52.1 : b.lat, b.lon === null ? 19.4 : b.lon);
    fields[i < 0 ? 'call' : 'comment'].focus();
  }
  function close() { dialog.hidden = true; paths.close(); dropMap(); }
  function done(saving) {
    return saving.then(function () { close(); draw(); }, function (e) { status.textContent = Jezyk.t(e.message); });
  }

  app.callFields(fields.call, fields.ssid);
  form.addEventListener('input', showFields);
  form.addEventListener('change', showFields);
  var paths = app.pathPicker(fields.path.parentNode.parentNode, fields.path, null, true);
  $('beacon-add').onclick = function () { show(-1); };
  $('beacon-close').onclick = close;
  twice($('beacon-delete'), Jezyk.t('Na pewno?'), function () {
    var items = list();
    items.splice(edited, 1);
    done(save(items));
  });
  Pomoc.onEscape(4, function () { return !dialog.hidden; }, close);
  form.onsubmit = function (e) {
    e.preventDefault();
    var entry = { call: app.getCall(fields.call, fields.ssid).toUpperCase(), comment: fields.comment.value, path: fields.path.value,
      minutes: fields.minutes.value, symbol: fields.symbol.value, passcode: foreign() ? fields.passcode.value.trim() : '',
      radio: fields.radio.checked, net: fields.net.checked, enabled: fields.enabled.checked,
      messages: fields.messages.checked, answer: fields.answer.checked, lat: at.lat, lon: at.lon, 'default': fields['default'].checked,
      igate: edited >= 0 && !!list()[edited].igate };
    var before = edited >= 0 && list()[edited].gps || '';
    entry.gps = fields.gps.checked ? gps.id : before === gps.id ? '' : before;  // cudzego wyboru nie kasujemy
    var items = list();
    if (entry['default']) items.forEach(function (x) { x['default'] = false; });  // domyślny jest jeden
    if (edited < 0) items.push(entry); else items[edited] = entry;
    done(save(items));
  };

  // okienko beacona iGate, otwierane z jego sekcji w Ustawieniach
  function showIgate() {
    list().forEach(function (b, i) { if (b.igate) show(i); });
  }

  return { draw: draw, note: note, showIgate: showIgate };
};
