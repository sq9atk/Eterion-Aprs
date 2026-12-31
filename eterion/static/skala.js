'use strict';
// Podziałka mapy: kilometry u góry, mile pod spodem, obie od tego samego zera i z tą samą liczbą.
// W pionowej („Podziałka pionowa”) mile stoją z lewej, kilometry z prawej, osiami do siebie, z zerem na dole. Każdą można wyłączyć osobno. Dłuższa (mile) zajmuje przy 100% do 45% szerokości mapy; „Skala” w „Wymiarach” zmienia
// długość, liczby i kreski. Jedna dla obu silników; kolory ma w style.css wg kolorów mapy.
window.Skala = function () {
  var MILE = 1609.344;
  var NICE = [8, 6, 5, 4, 3, 2.4, 2, 1.6, 1.2, 1];  // wszystkie dają równą liczbę także w połowie
  var box = el('div', 'skala leaflet-control');
  var km = ruler('km'), miles = ruler('mile');

  function el(tag, cls, parent) {
    var e = window.Pomoc.el(tag, cls);
    if (parent) parent.appendChild(e);
    return e;
  }
  function ruler(kind) {
    var row = el('div', 'skala-' + kind, box), ticks = [], labels = [];
    for (var i = 0; i <= 8; i++) ticks[i] = el('i', '', row);
    for (i = 0; i <= 2; i++) (labels[i] = el('span', '', row)).style.left = i * 50 + '%';
    return { row: row, ticks: ticks, labels: labels, unit: el('b', '', row) };
  }
  // największa „okrągła” liczba nie większa niż most
  function nice(most) {
    var unit = Math.pow(10, Math.floor(Math.log(most) / Math.LN10));
    for (var i = 0; NICE[i] * unit > most; i++);
    return NICE[i] * unit;
  }
  function fill(r, total, metres, unit, perMetre, font, pion) {
    var width = Math.round(total * metres / perMetre);
    r.row.style.height = pion ? width + 'px' : '';
    // pełne piksele, żeby każda kreska była tak samo gruba
    r.ticks.forEach(function (tick, i) {
      tick.style.left = pion ? '' : Math.round(width * i / 8) + 'px';
      tick.style.top = pion ? Math.round(width * (8 - i) / 8) + 'px' : '';
    });
    r.labels.forEach(function (label, i) {
      label.style.left = pion ? '' : i * 50 + '%';
      label.style.top = pion ? 100 - i * 50 + '%' : '';
    });
    // pionowa ma przy kreskach same liczby, a jednostkę raz pod spodem, żeby nie była szeroka
    r.unit.textContent = unit;
    r.unit.hidden = !pion;
    var longest = pion ? unit.length : 0;
    r.labels.forEach(function (label, i) {
      label.textContent = String(Math.round(total * i * 500) / 1000).replace('.', ',') + (pion ? '' : ' ' + unit);
      longest = Math.max(longest, label.textContent.length);
    });
    // pionowa jest tak szeroka jak jej liczby, żeby tło pod nią nie wystawało
    r.row.style.width = (pion ? Math.round(font * (1.1 + longest * 0.6)) : width) + 'px';
    r.labels[1].hidden = width / 2 < (pion ? font * 1.3 : longest * font * 0.6);  // duże liczby na krótkiej podziałce zachodziłyby na siebie
  }
  // show: { km, miles } co widać, size: wielkość z „Wymiarów”, font: wysokość liczb w px
  function draw(map, show, size, font) {
    var width = map.getContainer()[show.pion ? 'clientHeight' : 'clientWidth'];
    box.classList.toggle('pion', !!show.pion);
    box.classList.toggle('jedna', !(show.km && show.miles));
    miles.row.classList.toggle('sama', !show.km);  // sama rysuje się jak kilometrowa: kreski w górę
    km.row.hidden = !show.km;
    miles.row.hidden = !show.miles;
    box.hidden = !show.km && !show.miles;
    if (!width || box.hidden) return;
    var most = 0.7 * Math.max(0.3 * width, Math.min(0.65 * size * width, width - 5 * font));  // zapas na margines i skrajne liczby
    var metre = 40075016 * Math.cos(map.getCenter().lat * Math.PI / 180) / (256 * Math.pow(2, map.getZoom()));  // w 1 px
    var total = nice(most * metre / MILE);
    fill(miles, total, MILE, 'mi', metre, font, show.pion);
    if (total < 1) fill(km, total * 1000, 1, 'm', metre, font, show.pion);  // poniżej kilometra w metrach
    else fill(km, total, 1000, 'km', metre, font, show.pion);
  }
  return { box: box, draw: draw };
};
