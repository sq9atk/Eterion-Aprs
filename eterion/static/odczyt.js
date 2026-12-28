'use strict';
// Odczyt na górze mapy: lokator i współrzędne miejsca pod myszką. Klik w mapę zatrzymuje go w tym miejscu, żeby dało się
// dojechać do paska i skopiować; następny klik albo Esc puszcza. Pasek („box”) wkłada na mapę mapa.js.
// Co na nim jest, wybierają trzy pola w Ustawieniach → Mapa (klucz „odczyt”: po jednej cyfrze 0 albo 1); bez żadnego nie ma paska.
window.Odczyt = function (map, locator) {
  var $ = Pomoc.$, el = Pomoc.el, box = el('div', 'odczyt leaflet-control'), held = false, next = null;
  box.hidden = true;
  var qth = box.appendChild(el('span', 'qth')), pairs = [];
  for (var i = 0; i < 5; i++) pairs.push(part(qth, Jezyk.t('Kopiuj lokator do tego miejsca'), i));
  var decimal = part(box, Jezyk.t('Kopiuj współrzędne dziesiętne')), marine = part(box, Jezyk.t('Kopiuj stopnie i minuty'));
  var kinds = [qth, decimal, marine], any = true;
  var checks = [$('odczyt-qth'), $('odczyt-dziesietne'), $('odczyt-minuty')], saved = localStorage.getItem('odczyt');
  checks.forEach(function (c, i) {
    c.checked = !/^[01]{3}$/.test(saved) || saved.charAt(i) === '1';
    c.onchange = function () {
      localStorage.setItem('odczyt', checks.map(function (c) { return c.checked ? '1' : '0'; }).join(''));
      choose();
    };
  });
  choose();

  function choose() {
    kinds.forEach(function (k, i) { k.hidden = !checks[i].checked; });
    any = checks.some(function (c) { return c.checked; });
    if (!any) hold(false);
    box.hidden = !any || !decimal.textContent;  // pusty, dopóki myszka nie była nad mapą
  }

  function part(parent, title, pair) {
    var b = parent.appendChild(el('span', 'kopia'));
    b.title = title;
    b.onclick = function () {
      var marked = window.getSelection();
      if (String(marked) && box.contains(marked.anchorNode)) return;  // ktoś zaznacza myszą tekst paska
      var parts = pair === undefined ? [b] : pairs.slice(0, pair + 1);
      if (copy(parts.map(function (p) { return p.textContent; }).join(''))) flash(parts);
    };
    return b;
  }
  function copy(text) {  // „clipboard” nie działa w starym WebKicie
    var field = document.body.appendChild(el('textarea', 'schowek')), done = false;
    field.value = text;
    field.select();
    try { done = document.execCommand('copy'); } catch (e) { /* zostaje zaznaczenie myszą */ }
    document.body.removeChild(field);
    return done;
  }
  function flash(parts) {
    parts.forEach(function (p) { p.classList.add('gotowe'); });
    setTimeout(function () { parts.forEach(function (p) { p.classList.remove('gotowe'); }); }, 700);
  }

  function show(at) {
    var p = at.wrap(), name = locator(p.lat, p.lng, 4);
    pairs.forEach(function (b, i) { b.textContent = name.substr(2 * i, 2); });
    decimal.textContent = p.lat.toFixed(5) + ', ' + p.lng.toFixed(5);
    marine.textContent = Odczyt.minutes(p.lat, 2, 'NS', 3) + ' ' + Odczyt.minutes(p.lng, 3, 'EW', 3);
    box.hidden = false;
  }
  function hold(on) {
    held = on;
    box.classList.toggle('stoi', on);
  }
  map.on('click', function (e) {
    if (!any) return;
    hold(!held);
    show(e.latlng);
  });
  Pomoc.onEscape(0, function () { return held; }, function () { hold(false); });

  return {
    box: box,
    // ruch myszy nad mapą; najwyżej raz na klatkę, a przy przeciąganiu wcale
    move: function (e, toLatLng) {
      if (!any || held || e.buttons || box.contains(e.target)) return;
      if (!next) requestAnimationFrame(function () {
        var at = next();
        next = null;
        if (at && any && !held) show(at);
      });
      next = function () { return toLatLng(e); };
    }
  };
};
// stopnie i minuty z ułamkiem, jak na mapach morskich i w APRS: 50°18.074'N; bez „places” same stopnie. Także dla siatki w mapa.js
window.Odczyt.minutes = function (value, digits, letters, places) {
  var unit = places ? Math.pow(10, places) : 1 / 60, degree = Math.round(60 * unit), all = Math.round(Math.abs(value) * degree);
  var rest = places ? (all % degree / unit).toFixed(places) : '';
  return ('00' + Math.floor(all / degree)).slice(-digits) + '°' + (rest && (rest.length < places + 3 ? '0' : '') + rest + "'") + letters.charAt(value < 0 ? 1 : 0);
};
