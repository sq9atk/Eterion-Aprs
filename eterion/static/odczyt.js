'use strict';
// Odczyt na górze mapy: lokator i współrzędne miejsca pod myszką. Klik w mapę zatrzymuje go w tym miejscu, żeby dało się
// dojechać do paska i skopiować; następny klik albo Esc puszcza. Pasek („box”) wkłada na mapę mapa.js.
window.Odczyt = function (map, locator) {
  var el = Pomoc.el, box = el('div', 'odczyt leaflet-control'), held = false, next = null;
  box.hidden = true;
  var qth = box.appendChild(el('span', 'qth')), pairs = [];
  for (var i = 0; i < 5; i++) pairs.push(part(qth, 'Kopiuj lokator do tego miejsca', i));
  var decimal = part(box, 'Kopiuj współrzędne dziesiętne'), marine = part(box, 'Kopiuj stopnie i minuty');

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

  // stopnie i minuty z ułamkiem, jak na mapach morskich i w APRS: 50°18.074'N
  function minutes(value, digits, letters) {
    var all = Math.round(Math.abs(value) * 60000), rest = (all % 60000 / 1000).toFixed(3);
    return ('00' + Math.floor(all / 60000)).slice(-digits) + '°' + (rest.length < 6 ? '0' : '') + rest + "'" + letters.charAt(value < 0 ? 1 : 0);
  }
  function show(at) {
    var p = at.wrap(), name = locator(p.lat, p.lng, 4);
    pairs.forEach(function (b, i) { b.textContent = name.substr(2 * i, 2); });
    decimal.textContent = p.lat.toFixed(5) + ', ' + p.lng.toFixed(5);
    marine.textContent = minutes(p.lat, 2, 'NS') + ' ' + minutes(p.lng, 3, 'EW');
    box.hidden = false;
  }
  function hold(on) {
    held = on;
    box.classList.toggle('stoi', on);
  }
  map.on('click', function (e) {
    hold(!held);
    show(e.latlng);
  });
  Pomoc.onEscape(0, function () { return held; }, function () { hold(false); });

  return {
    box: box,
    // ruch myszy nad mapą; najwyżej raz na klatkę, a przy przeciąganiu wcale
    move: function (e, toLatLng) {
      if (held || e.buttons || box.contains(e.target)) return;
      if (!next) requestAnimationFrame(function () {
        var at = next();
        next = null;
        if (at && !held) show(at);
      });
      next = function () { return toLatLng(e); };
    }
  };
};
