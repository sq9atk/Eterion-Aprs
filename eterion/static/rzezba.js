'use strict';
// Cieniowana rzeźba terenu pod mapą prostą i wektorową. Obrazki z mapa-rzezba (tools/mapa_rzezba.py): komórki jak
// w mapa-prosta, przy oddaleniu jeden przeglądowy. To sam cień i światło z przezroczystością, więc pasują do palet.
var rzezba = (function () {
  var cache = {};
  // '0' wyłączone (domyślnie, bo szybkość ważniejsza), '' zwykłe, '2' mocne
  function level() {
    var v = localStorage.getItem('rzezba');
    return v === '' || v === '2' ? v : '0';
  }
  function on() { return level() !== '0'; }
  // obrazek albo null, gdy go nie ma; obietnica, bo kafelek prostej mapy czeka na komplet
  function load(name) {
    if (!cache[name]) {
      var entry = cache[name] = { img: null };
      entry.promise = new Promise(function (done) {
        var img = new Image();
        img.onload = function () { entry.img = img; done(img); };
        img.onerror = function () { delete cache[name]; done(null); };
        img.src = 'mapa-rzezba/' + name + '.png';
      });
    }
    return cache[name];
  }
  // info to spis mapy prostej; x i y przeliczają długość i szerokość na piksele płótna
  function paint(ctx, img, name, info, x, y, dark) {
    ctx.globalAlpha = dark ? 0.6 : 0.8;
    place(ctx, img, name, info, x, y);
    // mocne to ten sam obrazek położony dwa razy: w większości Polski teren jest płaski i cień ledwo widać
    if (level() === '2') place(ctx, img, name, info, x, y);
    ctx.globalAlpha = 1;
  }
  // obrazek komórki na jej miejscu na mapie; tak samo leżą tereny.js
  function place(ctx, img, name, info, x, y) {
    var at = name.split('_'), ogolna = name === 'ogolna';
    var w = ogolna ? info.w : info.w + at[0] * info.dx, e = ogolna ? 24.4 : w + info.dx;
    var s = ogolna ? info.s : info.s + at[1] * info.dy, n = ogolna ? 55 : s + info.dy;
    // w pasach po pół stopnia, bo odwzorowanie mapy rozciąga północ mocniej niż południe
    var strips = Math.round((n - s) / 0.5) || 1, high = img.height / strips;
    var left = Math.round(x(w)), wide = Math.round(x(e)) - left;
    for (var i = 0; i < strips; i++) {
      var top = Math.round(y(n - i * (n - s) / strips)), bottom = Math.round(y(n - (i + 1) * (n - s) / strips));
      if (bottom > top && wide > 0) ctx.drawImage(img, 0, i * high, img.width, high, left, top, wide, bottom - top);
    }
  }
  return { level: level, on: on, load: load, paint: paint, place: place };
}());
