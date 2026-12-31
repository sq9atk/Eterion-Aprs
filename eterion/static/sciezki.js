'use strict';
// „Dostępne ścieżki”: ścieżki podstawowe i przez digi, które tu naprawdę słychać.
// Zwraca funkcję, która dokłada przycisk z listą za wskazanym polem.
window.Sciezki = function (app) {
  var el = Pomoc.el, spin = Pomoc.spin, api = Pomoc.api, kmText = Pomoc.kmText, ago = app.ago, distance = app.distance;

  function times(n) { return Jezyk.t('razy') + ': ' + n; }
  function pathNote(item, part) {
    if (part === 'basic') {
      if (!item.skill) return item.note;
      return item.note + ' ' + (item.digis.length ? Jezyk.t('Tu obsługuje to: {0}.').replace('{0}', item.digis.join(', ')) : Jezyk.t('Nie wiadomo jeszcze, czy robi to któreś digi, które Cię słyszy.'));
    }
    if (part === 'peer') return item.path ? Jezyk.t('Tędy przyszła ostatnia ramka rozmówcy, tylko w drugą stronę.') : Jezyk.t('Słyszysz rozmówcę bezpośrednio.');
    if (item.then) return Jezyk.t('Najpierw {0}, potem digi regionalne, na przykład {1}.').replace('{0}', item.digis[0]).replace('{1}', item.then.join(' ' + Jezyk.t('albo') + ' '));
    if (item.link) return Jezyk.t('{0} słyszy {1} ({2}).').replace('{0}', item.digis[1]).replace('{1}', item.digis[0]).replace('{2}', times(item.link));
    return Jezyk.t('Powtórzył Twoją ramkę {0}').replace('{0}', times(item.us)) + (item.ts ? ', ' + Jezyk.t('ostatnio {0}').replace('{0}', ago(item.ts)) : '') + '.';
  }
  // pierwsza stacja pośrednicząca ścieżki: odległość i klocki dekoderów z jej ostatniej ramki odebranej radiem
  function firstDigi(item, digis) {
    var name = item.digis[0], digi = name && digis[name];
    if (!digi) return null;
    var line = el('span', 'digi-info'), at = app.stations()[name] || (digi.lat !== undefined ? digi : null), far = at && distance(at);
    line.appendChild(el('span', '', name + (far ? ' · ' + kmText(far.km) : '')));
    if (digi.audio) line.appendChild(app.decoders(digi));
    return line;
  }
  var pinned = null;  // ścieżka zostawiona na mapie przyciskiem: { args, button, veil }
  var back = el('button', 'main map-back', Jezyk.t('Wróć do okienka'));
  back.type = 'button';
  back.hidden = true;
  back.onclick = unpin;
  document.body.appendChild(back);
  Pomoc.onEscape(9, function () { return !back.hidden; }, unpin);
  function draw(args) { app.showPath.apply(null, args || [null]); }
  function unpin() {
    if (!pinned) return;
    var was = pinned;
    pinned = null;
    was.button.setAttribute('aria-pressed', 'false');
    back.hidden = true;
    draw(null);
    if (was.veil) { was.veil.classList.remove('na-mapie'); was.button.focus(); }
  }
  // drugie kliknięcie zdejmuje; okienko, które zasłania mapę, chowa się do „Wróć do okienka”,
  // chyba że ścieżka idzie na jego własną mapkę (`mini`)
  function pin(button, args) {
    var same = pinned && pinned.button === button;
    unpin();
    if (same) return;
    var mini = args[3];
    pinned = { args: args, button: button, veil: !mini && button.closest('.veil') };
    button.setAttribute('aria-pressed', 'true');
    if (pinned.veil) { pinned.veil.classList.add('na-mapie'); back.hidden = false; back.focus(); }
    draw(args);
    if (mini) mini.map.getContainer().scrollIntoView({ block: 'nearest' });  // w wąskim oknie mapka leży pod listą
  }
  function mapButton(args) {
    var b = el('button', 'na-mapie-guzik'), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), shape = document.createElementNS(svg.namespaceURI, 'path');
    b.type = 'button';
    var ready = app.hasPath.apply(null, args);  // bez tego zostaje wyszarzony, z wyjaśnieniem w dymku
    b.title = Jezyk.t(ready ? 'Pokaż ścieżkę na mapie' : 'Nie da się pokazać na mapie: nie znamy jeszcze pozycji digi z tej ścieżki.');
    b.setAttribute('aria-label', b.title);
    b.setAttribute('aria-disabled', !ready);
    b.setAttribute('aria-pressed', 'false');
    svg.setAttribute('viewBox', '0 0 24 24');
    shape.setAttribute('d', 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14');
    svg.appendChild(shape);
    b.appendChild(svg);
    var why = el('p', 'nie-da-sie', b.title);
    b.onclick = function () {
      if (ready) pin(b, args);
      else if (why.parentNode) why.parentNode.removeChild(why);
      else {  // dymka nie widać po samym kliknięciu
        var list = b.parentNode.parentNode;
        list.insertBefore(why, b.parentNode.nextSibling);
        var below = why.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom;
        if (below > 0) list.scrollTop += below;
      }
    };
    return b;
  }
  // `miniOf`: pole beacona. Daje mapkę jego okienka, a znaczek „domyślna”, który dotyczy depesz, odpada
  function pathPicker(after, input, peerOf, miniOf) {
    var box = el('div', 'paths'), toggle = el('button', 'main', Jezyk.t('Dostępne ścieżki')), list = el('div', 'list');
    toggle.type = 'button';
    list.hidden = true;
    var probe = el('div', 'probe'), ask = el('button', '', Jezyk.t('Odpytaj')), note = el('p'), timer = 0;
    var WAIT = 120, EVERY = 10;  // tyle sekund czekamy na ramki i co tyle odświeżamy listę
    ask.type = 'button';
    ask.title = Jezyk.t('Nada przez radio zapytanie ?APRS? przez digi; lista uzupełni się z odebranych ramek');
    probe.hidden = true;
    probe.appendChild(ask);
    probe.appendChild(note);
    box.appendChild(toggle);
    box.appendChild(probe);
    box.appendChild(list);
    after.parentNode.insertBefore(box, after.nextSibling);
    function close() { list.hidden = probe.hidden = true; stop(); toggle.textContent = Jezyk.t('Dostępne ścieżki'); unpin(); draw(null); }
    function fill(data, peer) {
      unpin();
      list.textContent = '';
      [['basic', Jezyk.t('Podstawowe')], ['peer', Jezyk.t('Sprawdzona droga do {0}').replace('{0}', peer)], ['heard', Jezyk.t('Przez digi, które Cię słyszą')]].forEach(function (part) {
        if (part[0] === 'peer' && !data.peer.length) return;
        list.appendChild(el('h4', '', part[1]));
        if (!data[part[0]].length) list.appendChild(el('p', '', Jezyk.t('Żadne digi nie powtórzyło jeszcze Twojej ramki. Lista uzupełni się sama, na przykład po nadaniu beacona.')));
        data[part[0]].forEach(function (item) {
          var b = el('button'), digi = part[0] === 'heard' && item.digis.length === 1 && data.digis[item.path];
          b.type = 'button';
          b.appendChild(el('b', '', item.path || Jezyk.t('bez digi')));
          if (!miniOf && item.path === data.default) b.appendChild(el('em', '', Jezyk.t('domyślna')));
          if (digi && digi.wide1) b.appendChild(el('em', '', 'WIDE1-1'));
          if (digi && digi.widen) b.appendChild(el('em', '', 'WIDE2'));
          var first = firstDigi(item, data.digis);
          if (first) b.appendChild(first);
          b.appendChild(el('small', '', pathNote(item, part[0])));
          var args = [item, data.digis, peer, miniOf && miniOf()], row = el('div', 'row');
          b.onmouseenter = b.onfocus = function () { draw(args); };
          b.onmouseleave = b.onblur = function () { draw(pinned && pinned.args); };
          b.onclick = function () {
            input.value = item.path;
            if (input.oninput) input.oninput();
            close();
          };
          row.appendChild(b);
          row.appendChild(mapButton(args));
          list.appendChild(row);
        });
      });
    }
    function stop() { clearInterval(timer); timer = 0; ask.disabled = false; note.textContent = ''; }
    // odświeżenie nie rusza listy, gdy ścieżka z niej leży na mapie
    function load(again) {
      var peer = peerOf ? peerOf() : null;
      return api('/api/paths' + (peer ? '/' + encodeURIComponent(peer) : '')).then(function (data) {
        if (list.hidden || (again && pinned) || (peerOf && peer !== peerOf())) return;
        var at = list.scrollTop;
        fill(data, peer);
        list.scrollTop = at;
      }, function (e) { list.textContent = ''; list.appendChild(el('p', '', e.message)); });
    }
    Pomoc.twice(ask, Jezyk.t('Nadać przez radio?'), function () {
      ask.disabled = true;
      note.textContent = Jezyk.t('Wysyłam…');
      api('/api/query', { code: 'APRS', to: null, digi: true }).then(function () {
        var left = WAIT;
        function tick() {
          note.textContent = Jezyk.t('Czekam na ramki, jeszcze {0} s').replace('{0}', left);
          if (left % EVERY === 0 && left < WAIT) load(true);
          if (!left--) { stop(); note.textContent = Jezyk.t('Koniec nasłuchu.'); }
        }
        if (list.hidden) return stop();
        tick();
        timer = setInterval(tick, 1000);
      }, function (e) { ask.disabled = false; note.textContent = Jezyk.t(e.message); });
    });
    toggle.onclick = function () {
      if (!list.hidden) { close(); return; }
      list.hidden = false;
      probe.hidden = !app.config().direwolf.enabled;  // ścieżki przez digi pozna tylko radio
      toggle.textContent = Jezyk.t('Zwiń podpowiedzi');
      list.textContent = '';
      list.appendChild(spin(Jezyk.t('Sprawdzam digi')));
      load();
    };
    return { close: close };
  }

  return pathPicker;
};
