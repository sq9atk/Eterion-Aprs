'use strict';
// „Podpowiedz ścieżkę”: ścieżki podstawowe i przez przekaźniki, które tu naprawdę słychać.
// Zwraca funkcję, która dokłada przycisk z listą za wskazanym polem.
window.Sciezki = function (app) {
  var el = Pomoc.el, spin = Pomoc.spin, api = Pomoc.api, kmText = Pomoc.kmText, ago = app.ago, distance = app.distance;

  function times(n) { return n === 1 ? 'raz' : n + ' razy'; }
  function pathNote(item, part) {
    if (part === 'basic') {
      if (!item.skill) return item.note;
      return item.note + (item.digis.length ? ' Tu obsługuje to: ' + item.digis.join(', ') + '.' : ' Nie wiadomo jeszcze, czy robi to któryś przekaźnik, który Cię słyszy.');
    }
    if (part === 'peer') return item.path ? 'Tędy przyszła ostatnia ramka rozmówcy, tylko w drugą stronę.' : 'Słyszysz rozmówcę bezpośrednio.';
    if (item.then) return 'Najpierw ' + item.digis[0] + ', potem duży przekaźnik, na przykład ' + item.then.join(' albo ') + '.';
    if (item.link) return item.digis[1] + ' słyszy ' + item.digis[0] + ' (' + times(item.link) + ').';
    var s = app.stations()[item.path], d = s && distance(s);
    return 'Powtórzył Twoją ramkę ' + times(item.us) + (item.ts ? ', ostatnio ' + ago(item.ts) : '') + (d ? ', ' + kmText(d.km) + ' stąd' : '') + '.';
  }
  // `beacon`: pole radiolatarni, więc bez znaczka „domyślna”, który dotyczy depesz
  function pathPicker(after, input, peerOf, beacon) {
    var box = el('div', 'paths'), toggle = el('button', '', 'Podpowiedz ścieżkę'), list = el('div', 'list');
    toggle.type = 'button';
    list.hidden = true;
    box.appendChild(toggle);
    box.appendChild(list);
    after.parentNode.insertBefore(box, after.nextSibling);
    function close() { list.hidden = true; toggle.textContent = 'Podpowiedz ścieżkę'; app.showPath(null); }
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
          if (!beacon && item.path === data.default) b.appendChild(el('em', '', 'domyślna'));
          if (digi && digi.wide1) b.appendChild(el('em', '', 'WIDE1-1'));
          if (digi && digi.widen) b.appendChild(el('em', '', 'WIDE2'));
          b.appendChild(el('small', '', pathNote(item, part[0])));
          b.onmouseenter = b.onfocus = function () { app.showPath(item, data.digis, peer); };
          b.onmouseleave = b.onblur = function () { app.showPath(null); };
          b.onclick = function () {
            input.value = item.path;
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

  return pathPicker;
};
