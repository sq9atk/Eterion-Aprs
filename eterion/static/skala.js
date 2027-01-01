'use strict';
// Podziałka mapy w kilometrach albo w milach, pozioma lub pionowa („Podziałka pionowa”, z zerem na dole). Zajmuje
// do 45% szerokości mapy, a wielkość liczb idzie za „Rozmiarem tekstu”. Jedna dla obu silników;
// kolory ma w style.css wg kolorów mapy.
window.Skala = function () {
  var MILE = 1609.344;
  var NICE = [8, 6, 5, 4, 3, 2.4, 2, 1.6, 1.2, 1];  // wszystkie dają równą liczbę także w połowie
  var box = el('div', 'skala leaflet-control');
  var row = el('div', '', box), ticks = [], labels = [], sign;
  for (var n = 0; n <= 8; n++) ticks[n] = el('i', '', row);
  for (n = 0; n <= 2; n++) labels[n] = el('span', '', row);
  sign = el('b', '', row);

  function el(tag, cls, parent) {
    var e = window.Pomoc.el(tag, cls);
    if (parent) parent.appendChild(e);
    return e;
  }
  // największa „okrągła” liczba nie większa niż most
  function nice(most) {
    var unit = Math.pow(10, Math.floor(Math.log(most) / Math.LN10));
    for (var i = 0; NICE[i] * unit > most; i++);
    return NICE[i] * unit;
  }
  function fill(total, metres, unit, perMetre, font, pion) {
    var width = Math.round(total * metres / perMetre);
    row.style.height = pion ? width + 'px' : '';
    // pełne piksele, żeby każda kreska była tak samo gruba
    ticks.forEach(function (tick, i) {
      tick.style.left = pion ? '' : Math.round(width * i / 8) + 'px';
      tick.style.top = pion ? Math.round(width * (8 - i) / 8) + 'px' : '';
    });
    labels.forEach(function (label, i) {
      label.style.left = pion ? '' : i * 50 + '%';
      label.style.top = pion ? 100 - i * 50 + '%' : '';
    });
    // pionowa ma przy kreskach same liczby, a jednostkę raz pod spodem, żeby nie była szeroka
    sign.textContent = unit;
    sign.hidden = !pion;
    var longest = pion ? unit.length : 0;
    labels.forEach(function (label, i) {
      label.textContent = String(Math.round(total * i * 500) / 1000).replace('.', ',') + (pion ? '' : ' ' + unit);
      longest = Math.max(longest, label.textContent.length);
    });
    // pionowa jest tak szeroka jak jej liczby, żeby tło pod nią nie wystawało
    row.style.width = (pion ? Math.round(font * (1.1 + longest * 0.6)) : width) + 'px';
    labels[1].hidden = width / 2 < (pion ? font * 1.3 : longest * font * 0.6);  // duże liczby na krótkiej podziałce zachodziłyby na siebie
  }
  // show: { unit: 'km', 'mile' albo '' (bez podziałki), pion }, font: wysokość liczb w px
  function draw(map, show, font) {
    var width = map.getContainer()[show.pion ? 'clientHeight' : 'clientWidth'];
    box.classList.toggle('pion', !!show.pion);
    box.hidden = !show.unit;
    if (!width || box.hidden) return;
    var most = 0.7 * Math.max(0.3 * width, Math.min(0.65 * width, width - 5 * font));  // zapas na margines i skrajne liczby
    var metre = 40075016 * Math.cos(map.getCenter().lat * Math.PI / 180) / (256 * Math.pow(2, map.getZoom()));  // w 1 px
    var one = show.unit === 'mile' ? [MILE, 'mi'] : most * metre < 1000 ? [1, 'm'] : [1000, 'km'];
    fill(nice(most * metre / one[0]), one[0], one[1], metre, font, show.pion);
  }
  return { box: box, draw: draw };
};
