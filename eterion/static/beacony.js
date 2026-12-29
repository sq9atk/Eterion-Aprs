'use strict';
// Dodatkowe beacony: lista w Ustawieniach i okienko jednego z nich z mapką. Program zapisuje zawsze całą listę.
window.Beacony = function (app) {
  var $ = Pomoc.$, el = Pomoc.el, api = Pomoc.api, symbol = Pomoc.symbol, twice = Pomoc.twice;
  var dialog = $('beacon-dialog'), form = dialog.firstElementChild, fields = form.elements, status = form.querySelector('[role=status]');
  var map = null, marker = null, at = null, edited = -1;
  var waits = {};  // znak: do kiedy po nadaniu przycisk jest szary (BEACON_GAP w core.py)

  function list() { return (app.config() && app.config().beacons || []).slice(); }
  function save(items) { return api('/api/beacons', { beacons: items }).then(app.saved); }
  function ways(b) {
    return [b.radio ? Jezyk.t('eter') : '', b.net ? Jezyk.t('net') : ''].filter(Boolean).join(', ');
  }

  function row(b, i) {
    var li = el('li'), on = li.appendChild(el('input')), open = li.appendChild(el('button')), send = li.appendChild(el('button', 'send main')), frames = li.appendChild(el('button', 'pakiety'));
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
    open.type = 'button';
    open.appendChild(symbol(b.symbol));
    var text = open.appendChild(el('span', 'text'));
    text.appendChild(el('b', '', b.call));
    text.appendChild(el('small', '', [b.comment, Jezyk.t('minut:') + ' ' + b.minutes, ways(b)].filter(Boolean).join(' · ')));
    open.appendChild(el('span', 'go', '›'));
    open.onclick = function () { show(i); };
    send.type = 'button';
    send.title = Jezyk.t('Nadaj teraz');
    send.setAttribute('aria-label', Jezyk.t('Nadaj teraz') + ': ' + b.call);
    function paint() {
      var left = Math.ceil(((waits[b.call] || 0) - Date.now()) / 1000);
      send.disabled = left > 0;
      send.innerHTML = left > 0 ? '' : '<svg class="ico" aria-hidden="true"><use xlink:href="#i-piorun"/></svg>';
      if (left > 0) { send.textContent = left; setTimeout(function () { if (document.contains(send)) paint(); }, 1000); }
    }
    send.onclick = function () {
      send.disabled = true;
      api('/api/beacon', { call: b.call }).then(function () {
        waits[b.call] = Date.now() + 30000;
        $('beacons-state').textContent = Jezyk.t('Nadano {0}').replace('{0}', b.call);
        paint();
      }, function (e) { $('beacons-state').textContent = e.message; paint(); });
    };
    paint();
    frames.type = 'button';
    frames.title = Jezyk.t('Pakiety');
    frames.setAttribute('aria-label', Jezyk.t('Pakiety') + ': ' + b.call);
    frames.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-z-frames"/></svg>';
    frames.onclick = function () { app.packets('/api/beacon-frames/' + encodeURIComponent(b.call)); };
    return li;
  }
  function draw() {
    var box = $('beacons'), items = list();
    box.textContent = '';
    items.forEach(function (b, i) { box.appendChild(row(b, i)); });
    $('beacons-state').textContent = items.length ? '' : Jezyk.t('Nie ma jeszcze dodatkowych beaconów.');
  }

  // --- okienko ---

  function place(lat, lon) {
    at = { lat: lat, lon: lon };
    $('beacon-place').textContent = lat.toFixed(5) + ', ' + lon.toFixed(5);
    if (marker) marker.remove(map);
    marker = wektorSilnik.marker([lat, lon], { interactive: false }).setIcon({ className: 'beacon-mark', iconSize: [24, 24], html: symbol(fields.symbol.value) });
    marker.addTo(map);
  }
  // mapka powstaje przy pierwszym otwarciu, gdy ma już wymiary; to wbudowana mapa, więc działa bez internetu
  function showMap(lat, lon) {
    if (!map) {
      map = wektorSilnik.map('beacon-map').setView([lat, lon], 12);
      wektorSilnik.control.zoom({ position: 'bottomright', zoomInTitle: Jezyk.t('Przybliż'), zoomOutTitle: Jezyk.t('Oddal') }).addTo(map);
      map.on('click', function (e) { place(e.latlng.lat, e.latlng.lng); });
    }
    map.setStyle(app.config().map_tone);
    map.invalidateSize();
    map.setView([lat, lon], 12);
    place(lat, lon);
  }

  var icons = Ikony.picker($('beacon-symbol-list'), $('beacon-symbol-now'), function (code) {
    fields.symbol.value = code;
    if (at) place(at.lat, at.lon);
  });
  $('beacon-symbols').ontoggle = icons.build;

  function show(i) {
    var config = app.config(), b = list()[i] || { call: config.call.split('-')[0], symbol: '/-', comment: '', path: config.beacon.path,
      minutes: 30, radio: true, net: true, enabled: true, lat: config.lat, lon: config.lon };
    edited = i;
    form.reset();
    app.setCall(fields.call, fields.ssid, b.call);
    ['comment', 'path', 'minutes', 'symbol'].forEach(function (k) { fields[k].value = b[k]; });
    ['radio', 'net', 'enabled'].forEach(function (k) { fields[k].checked = b[k]; });
    icons.show(b.symbol);
    $('beacon-symbols').open = false;
    $('beacon-delete').hidden = i < 0;
    status.textContent = '';
    dialog.hidden = false;
    form.scrollTop = 0;
    showMap(b.lat === null ? 52.1 : b.lat, b.lon === null ? 19.4 : b.lon);
    fields.call.focus();
  }
  function close() { dialog.hidden = true; paths.close(); }
  function done(items) {
    return save(items).then(function () { close(); draw(); }, function (e) { status.textContent = e.message; });
  }

  app.callFields(fields.call, fields.ssid);
  var paths = app.pathPicker(fields.path.parentNode, fields.path, null, true);
  $('beacon-add').onclick = function () { show(-1); };
  $('beacon-close').onclick = close;
  twice($('beacon-delete'), Jezyk.t('Na pewno?'), function () {
    var items = list();
    items.splice(edited, 1);
    done(items);
  });
  Pomoc.onEscape(4, function () { return !dialog.hidden; }, close);
  form.onsubmit = function (e) {
    e.preventDefault();
    var items = list(), entry = { call: app.getCall(fields.call, fields.ssid).toUpperCase(), lat: at.lat, lon: at.lon,
      comment: fields.comment.value, path: fields.path.value, minutes: fields.minutes.value, symbol: fields.symbol.value,
      radio: fields.radio.checked, net: fields.net.checked, enabled: fields.enabled.checked };
    if (edited < 0) items.push(entry); else items[edited] = entry;
    done(items);
  };

  return { draw: draw };
};
