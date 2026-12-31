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
  // drugie kliknięcie zdejmuje; okienko, które zasłania mapę, chowa się do „Wróć do okienka”
  function pin(button, args) {
    var same = pinned && pinned.button === button;
    unpin();
    if (same) return;
    pinned = { args: args, button: button, veil: button.closest('.veil') };
    button.setAttribute('aria-pressed', 'true');
    if (pinned.veil) { pinned.veil.classList.add('na-mapie'); back.hidden = false; back.focus(); }
    draw(args);
  }
  function mapButton(args) {
    var b = el('button', 'na-mapie-guzik'), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), shape = document.createElementNS(svg.namespaceURI, 'path');
    b.type = 'button';
    b.title = Jezyk.t('Pokaż ścieżkę na mapie');
    b.setAttribute('aria-label', b.title);
    b.setAttribute('aria-pressed', 'false');
    svg.setAttribute('viewBox', '0 0 24 24');
    shape.setAttribute('d', 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14');
    svg.appendChild(shape);
    b.appendChild(svg);
    b.onclick = function () { pin(b, args); };
    return b;
  }
  // `beacon`: pole beacona, więc bez znaczka „domyślna”, który dotyczy depesz
  function pathPicker(after, input, peerOf, beacon) {
    var box = el('div', 'paths'), toggle = el('button', 'main', Jezyk.t('Dostępne ścieżki')), list = el('div', 'list');
    toggle.type = 'button';
    list.hidden = true;
    box.appendChild(toggle);
    box.appendChild(list);
    after.parentNode.insertBefore(box, after.nextSibling);
    function close() { list.hidden = true; toggle.textContent = Jezyk.t('Dostępne ścieżki'); unpin(); draw(null); }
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
          if (!beacon && item.path === data.default) b.appendChild(el('em', '', Jezyk.t('domyślna')));
          if (digi && digi.wide1) b.appendChild(el('em', '', 'WIDE1-1'));
          if (digi && digi.widen) b.appendChild(el('em', '', 'WIDE2'));
          var first = firstDigi(item, data.digis);
          if (first) b.appendChild(first);
          b.appendChild(el('small', '', pathNote(item, part[0])));
          var args = [item, data.digis, peer], row = el('div', 'row');
          b.onmouseenter = b.onfocus = function () { draw(args); };
          b.onmouseleave = b.onblur = function () { draw(pinned && pinned.args); };
          b.onclick = function () {
            input.value = item.path;
            if (input.oninput) input.oninput();
            close();
          };
          row.appendChild(b);
          if (app.hasPath.apply(null, args)) row.appendChild(mapButton(args));
          list.appendChild(row);
        });
      });
    }
    toggle.onclick = function () {
      if (!list.hidden) { close(); return; }
      var peer = peerOf ? peerOf() : null;
      list.hidden = false;
      toggle.textContent = Jezyk.t('Zwiń podpowiedzi');
      list.textContent = '';
      list.appendChild(spin(Jezyk.t('Sprawdzam digi')));
      api('/api/paths' + (peer ? '/' + encodeURIComponent(peer) : '')).then(function (data) {
        if (!peerOf || peer === peerOf()) fill(data, peer);
      }, function (e) { list.textContent = ''; list.appendChild(el('p', '', e.message)); });
    };
    return { close: close };
  }

  return pathPicker;
};
