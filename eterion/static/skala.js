'use strict';
// Podziałka mapy: kilometry u góry, mile pod spodem, obie od tego samego zera i z tą samą liczbą.
// Dłuższa (mile) zajmuje do 60% szerokości mapy. Jedna dla obu silników; kolory ma w style.css wg kolorów mapy.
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
    return { row: row, ticks: ticks, labels: labels };
  }
  // największa „okrągła” liczba nie większa niż most
  function nice(most) {
    var unit = Math.pow(10, Math.floor(Math.log(most) / Math.LN10));
    for (var i = 0; NICE[i] * unit > most; i++);
    return NICE[i] * unit;
  }
  function fill(r, total, metres, unit, perMetre) {
    var width = Math.round(total * metres / perMetre);
    r.row.style.width = width + 'px';
    r.ticks.forEach(function (tick, i) { tick.style.left = Math.round(width * i / 8) + 'px'; });  // pełne piksele, żeby każda kreska była tak samo gruba
    r.labels.forEach(function (label, i) {
      label.textContent = String(Math.round(total * i * 500) / 1000).replace('.', ',') + ' ' + unit;
    });
  }
  function draw(map) {
    var width = map.getContainer().clientWidth;
    if (!width) return;
    var metre = 40075016 * Math.cos(map.getCenter().lat * Math.PI / 180) / (256 * Math.pow(2, map.getZoom()));  // w 1 px
    var total = nice(0.65 * width * metre / MILE);
    fill(miles, total, MILE, 'mi', metre);
    if (total < 1) fill(km, total * 1000, 1, 'm', metre);  // poniżej kilometra w metrach
    else fill(km, total, 1000, 'km', metre);
  }
  return { box: box, draw: draw };
};
