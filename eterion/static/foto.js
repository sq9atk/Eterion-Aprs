'use strict';
// Przygotowanie zdjęcia do czarnych i białych punktów. Dostaje odcienie szarości (0-255, wierszami) już po zmniejszeniu.
window.Foto = (function () {
  function clamp(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  /* Średnia z kwadratu o promieniu r, na brzegach tylko z tego, co jest w obrazku */
  function mean(v, w, h, r) {
    var sums = [], out = [], x, y;
    for (x = 0; x <= w; x++) sums.push(0);
    for (y = 0; y < h; y++) {
      var line = 0;
      sums.push(0);
      for (x = 0; x < w; x++) {
        line += v[y * w + x];
        sums.push(sums[y * (w + 1) + x + 1] + line);
      }
    }
    for (y = 0; y < h; y++) {
      var top = Math.max(0, y - r), end = Math.min(h, y + r + 1);
      for (x = 0; x < w; x++) {
        var left = Math.max(0, x - r), right = Math.min(w, x + r + 1);
        out.push((sums[end * (w + 1) + right] - sums[top * (w + 1) + right] - sums[end * (w + 1) + left] + sums[top * (w + 1) + left]) / ((end - top) * (right - left)));
      }
    }
    return out;
  }
  /* Rozmycie, które zostawia krawędzie (filtr prowadzony), żeby wokół postaci nie było poświaty */
  function smooth(v, w, h, r) {
    var m = mean(v, w, h, r), mm = mean(v.map(function (x) { return x * x; }), w, h, r), a = [], b = [];
    m.forEach(function (x, i) {
      var spread = Math.max(0, mm[i] - x * x);
      a.push(spread / (spread + .02));
      b.push(x * (1 - a[i]));
    });
    a = mean(a, w, h, r);
    b = mean(b, w, h, r);
    return v.map(function (x, i) { return a[i] * x + b[i]; });
  }
  /* Rozciąga odcienie na całą skalę, pomijając pojedyncze skrajne punkty */
  function stretch(v) {
    var s = v.slice().sort(function (a, b) { return a - b; }), low = s[Math.floor((s.length - 1) * .01)], high = s[Math.ceil((s.length - 1) * .99)];
    if (high - low < .04) return v.map(clamp);  // jednolita plama: nie ma czego wydobywać
    return v.map(function (x) { return clamp((x - low) / (high - low)); });
  }
  /* „HDR”: wyrównuje duże plamy światła i cienia, a drobne szczegóły wzmacnia. power 0-1 */
  function even(v, w, h, power) {
    function top(a, b) { return Math.max(a, b); }  // w pętli: duży obrazek nie mieści się w argumentach jednego wywołania
    function bottom(a, b) { return Math.min(a, b); }
    if (!power || v.reduce(top) - v.reduce(bottom) < .04) return v;
    var base = smooth(v, w, h, Math.max(2, Math.round(Math.min(w, h) / 8))), middle = 0;
    base.forEach(function (x) { middle += x / base.length; });
    var goal = middle + (.5 - middle) * .6 * power;  // za ciemne zdjęcie rozjaśnia, za jasne przyciemnia
    return v.map(function (x, i) { return goal + (base[i] - middle) * (1 - .55 * power) + (x - base[i]) * (1 + 2.2 * power); });
  }
  function sharpen(v, w, h, power) {
    var soft = mean(v, w, h, 1);
    return v.map(function (x, i) { return clamp(x + (x - soft[i]) * power); });
  }
  /* light od -1 do 1. Krzywa zmienia środek skali, przesunięcie także czystą czerń i biel */
  function lighten(v, light) {
    var gamma = Math.pow(2, -light * 1.3);
    return v.map(function (x) { return clamp(Math.pow(x, gamma) + light * .25); });
  }
  /* Rozprasza błąd na sąsiadów (Floyd-Steinberg), co drugi wiersz od prawej, żeby nie robiły się robaczki */
  function level(x, top) { return Math.round((1 - clamp(x)) * top); }  // jasność 0-1 na odcień: 0 biały, top czarny
  function scatter(v, w, h, top) {
    var black = [];
    v = v.slice();
    for (var y = 0; y < h; y++) {
      var way = y % 2 ? -1 : 1;
      for (var k = 0; k < w; k++) {
        var x = way > 0 ? k : w - 1 - k, i = y * w + x, ahead = x + way >= 0 && x + way < w, behind = x - way >= 0 && x - way < w;
        black[i] = top > 1 ? level(v[i], top) : +(v[i] < .5);
        var error = (v[i] - (1 - black[i] / top)) / 16;
        if (ahead) v[i + way] += error * 7;
        if (y + 1 === h) continue;
        if (behind) v[i + w - way] += error * 3;
        v[i + w] += error * 5;
        if (ahead) v[i + w + way] += error;
      }
    }
    return black;
  }
  /* Rozpraszanie uporządkowane (Bayer): każdy punkt porównany z progiem ze stałej siatki 8×8, stąd równa kratka */
  var BAYER = [0];
  [1, 2, 3].forEach(function () {  // 1×1 → 2×2 → 4×4 → 8×8
    var side = Math.sqrt(BAYER.length), next = [];
    BAYER.forEach(function (v, i) {
      var x = i % side, y = Math.floor(i / side);
      [[0, 0, 0], [1, 1, 1], [1, 0, 2], [0, 1, 3]].forEach(function (q) {
        next[(y + q[1] * side) * side * 2 + x + q[0] * side] = v * 4 + q[2];
      });
    });
    BAYER = next;
  });
  function ordered(v, w, h, top) {
    return v.map(function (x, i) {
      var tone = (1 - clamp(x)) * top, whole = Math.floor(tone);
      return whole + +(tone - whole > (BAYER[Math.floor(i / w) % 8 * 8 + i % w % 8] + .5) / 64);
    });
  }
  /* Odcienie punktów, od 0 (biały) do levels - 1 (czarny). way: „zdjecie” kropki, „bayer” kratka, „plamy” próg liczony osobno dla każdej okolicy; light od -100 do 100, hdr od 0 do 100 */
  function dots(gray, w, h, way, light, hdr, levels) {
    var top = (levels || 2) - 1;
    var v = stretch(even(stretch(gray.map(function (x) { return x / 255; })), w, h, hdr / 100));
    light /= 100;
    if (way !== 'plamy') return (way === 'bayer' ? ordered : scatter)(lighten(sharpen(v, w, h, .6), light), w, h, top);
    if (top > 1) return lighten(sharpen(smooth(v, w, h, 1), w, h, .3), light).map(function (x) { return level(x, top); });
    var near = mean(v, w, h, Math.max(3, Math.round(Math.min(w, h) / 6)));  // przed zmianą jasności, inaczej próg by ją zniósł
    return lighten(sharpen(v, w, h, .3), light).map(function (x, i) { return +(x < .5 + (near[i] - .5) * (.4 + .4 * hdr / 100)); });
  }
  /* Samo „HDR” na odcieniach 0-255, dla rysunku, który nie przechodzi przez dots */
  function boost(gray, w, h, hdr) {
    var v = gray.map(function (x) { return x / 255; });
    return even(v, w, h, hdr / 100).map(function (x) { return clamp(x) * 255; });
  }
  return { dots: dots, boost: boost };
}());
