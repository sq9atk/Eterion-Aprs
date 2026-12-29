'use strict';
// Lista beaconów w Ustawieniach i okienko jednego z nich. Pierwszy jest główny (znak i pozycja stacji, nie da się
// go usunąć), pod nim dodatkowe, z mapką; z tych program zapisuje zawsze całą listę.
window.Beacony = function (app) {
  var $ = Pomoc.$, el = Pomoc.el, api = Pomoc.api, cross = Pomoc.cross, symbol = Pomoc.symbol, twice = Pomoc.twice;
  var dialog = $('beacon-dialog'), form = dialog.firstElementChild, fields = form.elements, status = form.querySelector('[role=status]');
  var small = null, marker = null, at = null, moved = false, edited = -1;  // moved: kliknięto na mapce
  var MAIN = -2;  // numer głównego beacona; dodatkowe mają numery z listy, a -1 to nowy
  // znak: do kiedy przy nim napis „Wysłano” (sent) albo odliczanie po kliknięciu za wcześnie (wait)
  var notes = {};

  function list() { return (app.config() && app.config().beacons || []).slice(); }
  function save(items) { return api('/api/beacons', { beacons: items }).then(app.saved); }
  function main() {
    var config = app.config(), out = { call: config.call, lat: config.lat, lon: config.lon };
    Object.keys(config.beacon).forEach(function (k) { out[k] = config.beacon[k]; });
    return out;
  }
  function ways(b) {
    return [b.radio ? Jezyk.t('eter') : '', b.net ? Jezyk.t('net') : ''].filter(Boolean).join(', ');
  }

  function row(b, i) {
    var li = el('li'), on = li.appendChild(el(i === MAIN ? 'span' : 'input', 'on')), open = li.appendChild(el('button')), send = li.appendChild(el('button', 'send main'));
    // głównego nie da się wyłączyć ani usunąć, a jego ramek jest pełno w „Ramkach”: puste miejsca trzymają kolumny
    var frames = li.appendChild(el(i === MAIN ? 'span' : 'button', 'pakiety'));
    li.appendChild(i === MAIN ? el('span', 'del') : cross('beacon ' + b.call, Jezyk.t('Usuń beacon') + ': ' + b.call, function () {
      var items = list();
      items.splice(i, 1);
      save(items).catch(function (e) { $('beacons-state').textContent = e.message; });
    }));
    if (i !== MAIN) {
      on.type = 'checkbox';
      on.checked = b.enabled;
      on.title = Jezyk.t('Włączony');
      on.setAttribute('aria-label', Jezyk.t('Włączony') + ': ' + b.call);
      on.oninput = function (e) { e.stopPropagation(); };  // to nie jest pole formularza Ustawień
      on.onchange = function (e) {
        e.stopPropagation();
        var items = list();
        items[i] = JSON.parse(JSON.stringify(b));
        items[i].enabled = on.checked;
        save(items).catch(function (e) { on.checked = !on.checked; $('beacons-state').textContent = e.message; });
      };
      frames.type = 'button';
      frames.title = Jezyk.t('Pakiety');
      frames.setAttribute('aria-label', Jezyk.t('Pakiety') + ': ' + b.call);
      frames.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-z-frames"/></svg>';
      frames.onclick = function () { app.packets('/api/beacon-frames/' + encodeURIComponent(b.call)); };
    }
    open.type = 'button';
    open.appendChild(symbol(b.symbol));
    var text = open.appendChild(el('span', 'text'));
    var name = text.appendChild(el('b', '', b.call || Jezyk.t('Beacon główny')));
    var note = name.appendChild(el('em')), timer = 0;
    var about = [b.comment, Jezyk.t('minut:') + ' ' + b.minutes, ways(b) || Jezyk.t('wyłączony')];
    if (i === MAIN) about.unshift(Jezyk.t('główny'));
    text.appendChild(el('small', '', about.filter(Boolean).join(' · ')));
    open.appendChild(el('span', 'go', '›'));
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
      api('/api/beacon', i === MAIN ? {} : { call: b.call }).then(function () {
        send.disabled = false;
        notes[b.call] = { sent: Date.now() + 5000 };
        paint();
      }, function (e) {
        var wait = /można znów nadać za (\d+) s/.exec(e.message);
        send.disabled = false;
        if (wait) notes[b.call] = { wait: Date.now() + wait[1] * 1000 };
        else $('beacons-state').textContent = e.message;
        paint();
      });
    };
    paint();
    return li;
  }
  function draw() {
    var box = $('beacons'), items = list();
    box.textContent = '';
    box.appendChild(row(main(), MAIN));
    items.forEach(function (b, i) { box.appendChild(row(b, i)); });
    $('beacons-state').textContent = '';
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
    moved = false;
    small = app.miniMap('beacon-map', lat, lon, 12);
    small.map.on('click', function (e) { moved = true; place(e.latlng.lat, e.latlng.lng); });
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

  function part(name, hidden) {
    Array.prototype.forEach.call(form.querySelectorAll(name), function (node) { node.hidden = hidden; });
  }
  // własny znak z innym SSID korzysta z passcode z sekcji APRS-IS, więc pole jest tylko przy innym znaku
  function foreign() {
    var call = app.getCall(fields.call, fields.ssid).toUpperCase().split('-')[0];
    return edited !== MAIN && !!call && call !== app.config().call.split('-')[0];
  }
  function showPasscode() { $('beacon-passcode').hidden = !foreign() || !fields.net.checked; }
  function show(i) {
    var config = app.config(), b = i === MAIN ? main() : list()[i] || { call: config.call.split('-')[0], symbol: '/-', comment: '', path: config.beacon.path,
      minutes: 30, radio: true, net: true, enabled: true, lat: config.lat, lon: config.lon };
    edited = i;
    form.reset();
    app.setCall(fields.call, fields.ssid, b.call);
    ['comment', 'path', 'minutes', 'symbol'].forEach(function (k) { fields[k].value = b[k]; });
    ['radio', 'net', 'enabled'].forEach(function (k) { fields[k].checked = b[k]; });
    fields.passcode.value = b.passcode || '';
    showPasscode();
    icons.show(b.symbol);
    $('beacon-symbols').open = false;
    part('.extra', i === MAIN);
    part('.main-only', i !== MAIN);
    $('beacon-delete').hidden = i < 0;
    $('beacon-dialog-title').textContent = Jezyk.t(i === MAIN ? 'Beacon główny' : 'Dodatkowy beacon');
    status.textContent = '';
    dialog.hidden = false;
    form.scrollTop = 0;
    showMap(b.lat === null ? 52.1 : b.lat, b.lon === null ? 19.4 : b.lon);
    fields[i === MAIN ? 'comment' : 'call'].focus();
  }
  function close() { dialog.hidden = true; paths.close(); dropMap(); }
  function done(saving) {
    return saving.then(function () { close(); draw(); }, function (e) { status.textContent = e.message; });
  }

  app.callFields(fields.call, fields.ssid);
  form.addEventListener('input', showPasscode);
  form.addEventListener('change', showPasscode);
  var paths = app.pathPicker(fields.path.parentNode, fields.path, null, true);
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
    var entry = { comment: fields.comment.value, path: fields.path.value, minutes: fields.minutes.value, symbol: fields.symbol.value,
      radio: fields.radio.checked, net: fields.net.checked };
    if (edited !== MAIN || moved) {
      entry.lat = at.lat;
      entry.lon = at.lon;
    }
    if (edited === MAIN) return done(api('/api/beacons', { main: entry }).then(app.saved));
    entry.call = app.getCall(fields.call, fields.ssid).toUpperCase();
    entry.passcode = foreign() ? fields.passcode.value.trim() : '';
    entry.enabled = fields.enabled.checked;
    var items = list();
    if (edited < 0) items.push(entry); else items[edited] = entry;
    done(save(items));
  };

  return { draw: draw };
};
