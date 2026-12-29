'use strict';
// Okienko wysyłania obrazka: wybór, zmniejszanie do czarnych i białych punktów, napisy (litery z czcionka.js), wysłanie.
window.Wysylka = function (ways) {  // `ways`: „eter” / „net” rozmowy, którą prowadzi depesze.js
  var $ = Pomoc.$, el = Pomoc.el, api = Pomoc.api, choice = Pomoc.choice, paint = Pomoc.paint;
  var imageForm = (function (f) {
    return { caption: f.caption, file: f.file, light: f.light, hdr: f.hdr, zoom: f.zoom, digi: f.digi, radio: f.radio, aprsis: f.aprsis, at: f.at, band: f.band, outline: f.outline,
      font: choice(f.font), side: choice(f.side), look: choice(f.look),
      levels: choice(f.levels), frames: choice(f.frames), packing: choice(f.packing) };
  }($('image-dialog').querySelector('form').elements));
  /* Wybory nadawcy zostają na następny raz (localStorage, a przez widok.js także po zamknięciu programu) */
  var KEPT = ['side', 'look', 'font', 'levels', 'frames', 'packing'], KEPT_CHECKS = ['digi', 'band', 'outline'];
  function remember(name, value) {
    var kept = restored();
    kept[name] = value;
    localStorage.setItem('obrazek', JSON.stringify(kept));
  }
  function keepChoices(e) {
    var name = e.target.name;
    if (KEPT_CHECKS.indexOf(name) >= 0) remember(name, e.target.checked);
    else if (KEPT.indexOf(name) >= 0) remember(name, e.target.value);
  }
  function restored() {
    try { return JSON.parse(localStorage.getItem('obrazek')) || {}; } catch (error) { return {}; }
  }
  function restoreChoices() {
    var kept = restored();
    KEPT.forEach(function (name) {
      var field = imageForm[name], now = field.value;
      if (kept[name]) field.value = kept[name];
      if (!field.value) field.value = now;  // zapamiętany wybór, którego już nie ma, np. dawny rozmiar
    });
    imageForm.digi.checked = !!kept.digi;
    imageForm.band.checked = kept.band !== false;
    imageForm.outline.checked = kept.outline !== false;
    imageForm.at.value = kept.at === undefined ? 100 : kept.at;
    shade = +kept.shade || 0;
  }
  $('image-dialog').addEventListener('change', keepChoices);
  var photo = null, turned = 0, inverted = false, ready = null, sizeTimer = 0, drawTimer = 0, imageTo = null;
  var original = null;  // własny plik do zapisania w bibliotece po wysłaniu; sam tekst i obrazki z biblioteki zostają bez niego
  var centerX = .5, centerY = .5;  // środek kadru jako część szerokości i wysokości zdjęcia
  var shade = 0;  // kolor apli: 0 biała, 1 czarna, pomiędzy szarości; ułamek, żeby pasował do każdej liczby odcieni
  var view = null;  // ostatni kadr: rozmiar w punktach zdjęcia i ile ich przypada na punkt obrazka
  /* busy: coś się liczy, więc kręciołek w opisie i na podglądzie */
  function imageInfo(text, bad, busy) {
    var info = $('image-info');
    info.className = bad ? 'bad' : '';
    info.textContent = '';
    if (busy) info.appendChild(el('i', 'spin'));
    info.appendChild(document.createTextNode((busy ? ' ' : '') + text));
    $('image-view').parentNode.classList.toggle('liczy', !!busy);
  }
  function canvasOf(w, h) { var c = el('canvas'); c.width = w; c.height = h; return c; }
  /* Zmniejsza po połowie, bo starsze przeglądarki przy dużej różnicy gubią cienkie linie */
  function shrink(source, box, w, h) {
    var sw = box[2], sh = box[3], first = true;
    while (true) {
      var last = sw <= w * 2 && sh <= h * 2;
      var nw = last ? w : Math.max(w, Math.ceil(sw / 2)), nh = last ? h : Math.max(h, Math.ceil(sh / 2));
      var c = canvasOf(nw, nh), g = c.getContext('2d');
      if (first) { g.fillStyle = '#fff'; g.fillRect(0, 0, nw, nh); }
      if (first) g.drawImage(source, box[0], box[1], sw, sh, 0, 0, nw, nh);
      else g.drawImage(source, 0, 0, nw, nh);
      if (last) return c;
      source = c; sw = nw; sh = nh; first = false;
    }
  }
  /* Krój liter dla każdego boku obrazka: im większy obrazek, tym większe litery i więcej w nich punktów.
     Liczba to wysokość kratki znaku, a „*2” to ten sam krój dwa razy większy. */
  var LETTERS = {
    mala: { 20: '4x6', 50: '4x6', 80: '5x7', 100: '10', 150: '12', 200: '14', 300: '20', 400: '26', 500: '32', 600: '40' },
    zwykla: { 20: '4x6', 50: '5x7', 80: '10', 100: '12', 150: '17', 200: '20', 300: '32', 400: '40', 500: '52', 600: '32*2' },
    duza: { 20: '5x7', 50: '10', 80: '14', 100: '17', 150: '26', 200: '32', 300: '52', 400: '32*2', 500: '40*2', 600: '52*2' },
    wielka: { 20: '10', 50: '12', 80: '17', 100: '20', 150: '32', 200: '40', 300: '32*2', 400: '40*2', 500: '52*2', 600: '40*3' }
  };
  /* Krój z LETTERS: czcionka z CZCIONKA i ile razy ją powiększyć */
  function font(name) {
    var part = name.split('*'), f = CZCIONKA[part[0]], times = +part[1] || 1;
    return { data: f, times: times, w: f.w * times, h: f.h * times };
  }
  /* Znak jako wiersze krycia od 0 do 3. `soft`: z wygładzonymi krawędziami, jeżeli krój je ma */
  function glyph(name, c, soft) {
    var big = font(name), data0 = big.data, bits = soft && data0.smooth ? 2 : 1, digits = Math.ceil(data0.w * bits / 4);
    var at = CZCIONKA.znaki.indexOf(c), rows = [], x, y;
    if (at < 0) at = CZCIONKA.znaki.indexOf('?');
    var data = bits > 1 ? data0.smooth : data0.rows;
    for (y = 0; y < data0.h; y++) {
      var row = parseInt(data.substr((at * data0.h + y) * digits, digits), 16), wide = [];
      for (x = 0; x < data0.w; x++) {
        var dot = Math.floor(row / Math.pow(2, (data0.w - 1 - x) * bits)) % (1 << bits);
        for (var i = 0; i < big.times; i++) wide.push(bits > 1 ? dot : dot * 3);
      }
      for (var j = 0; j < big.times; j++) rows.push(wide);
    }
    return rows;
  }
  /* Tekst literami z punktów: wiersze, które się mieszczą, i liczba znaków, które się nie zmieściły */
  function layout(side, width) {
    var name = LETTERS[imageForm.font.value][side], w = font(name).w, h = font(name).h;
    var step = h + (h < 7 ? 0 : Math.max(1, Math.round(h / 10)));
    var pad = Math.max(2, Math.round(h / 7));  // odstęp napisu od krawędzi obrazka
    var columns = Math.max(1, Math.floor((width - 2) / w)), lines = [], line = '', most = Math.floor(side / step);
    imageForm.caption.value.split(/\s+/).forEach(function (word) {
      if (!word) return;
      if (line && line.length + 1 + word.length > columns) { lines.push(line); line = ''; }
      line += (line ? ' ' : '') + word;
      while (line.length > columns) { lines.push(line.slice(0, columns)); line = line.slice(columns); }
    });
    if (line) lines.push(line);
    // apla: równy odstęp nad wielkimi literami i pod linią pisma; ogonki (g, y) i kreski (Ó) mieszczą się w nim
    var inked = glyph(name, 'H', false).map(function (row) { return row.some(Boolean); });
    var cap = inked.indexOf(true), base = inked.lastIndexOf(true), air = Math.max(2, Math.round(h / 4));
    return { name: name, w: w, h: h, step: step, pad: pad, cap: cap, letter: base - cap + 1, air: air, columns: columns, most: most, lines: lines.slice(0, most), lost: lines.slice(most).join(' ').length };
  }
  /* `ink` to odcień liter, `outline` obwódki albo null; wygładzone brzegi liter mieszają się z tym, co jest pod nimi */
  function write(black, w, h, text, top, ink, outline, smooth) {
    var dots = [], edge = Math.max(1, Math.round(text.h / 14));  // obwódka grubsza przy dużych literach
    text.lines.forEach(function (line, n) {
      var left = Math.floor((w - line.length * text.w) / 2);
      line.split('').forEach(function (c, k) {
        if (c === ' ') return;
        glyph(text.name, c, smooth).forEach(function (row, y) {
          row.forEach(function (cover, x) {
            if (cover) dots.push([left + k * text.w + x, top + n * text.step + y, cover / 3]);
          });
        });
      });
    });
    function put(x, y, value, part) {
      var at = y * w + x;
      if (x >= 0 && y >= 0 && x < w && y < h) black[at] = Math.round(black[at] + (value - black[at]) * part);
    }
    if (outline !== null) dots.forEach(function (d) {  // żeby litery było widać na zdjęciu
      for (var y = -edge; y <= edge; y++) for (var x = -edge; x <= edge; x++) put(d[0] + x, d[1] + y, outline, 1);
    });
    dots.forEach(function (d) { put(d[0], d[1], ink, d[2]); });
  }
  /* Kadr zmniejszony do pola, w odcieniach szarości. Przy powiększeniu kadr wypełnia całe pole, jeśli zdjęcia starcza */
  function grays(maxW, maxH) {
    var pw = photo.naturalWidth, ph = photo.naturalHeight, side = turned % 2;
    var boxW = side ? maxH : maxW, boxH = side ? maxW : maxH;
    var scale = Math.min(boxW / pw, boxH / ph) * imageForm.zoom.value / 100;
    var cw = Math.min(pw, boxW / scale), ch = Math.min(ph, boxH / scale);
    centerX = Math.min(1 - cw / pw / 2, Math.max(cw / pw / 2, centerX));
    centerY = Math.min(1 - ch / ph / 2, Math.max(ch / ph / 2, centerY));
    view = { w: cw, h: ch, per: 1 / scale };
    var w = Math.max(8, Math.round(cw * scale)), h = Math.max(8, Math.round(ch * scale));
    var c = shrink(photo, [Math.max(0, centerX * pw - cw / 2), Math.max(0, centerY * ph - ch / 2), cw, ch], w, h);
    if (turned) {
      var t = side ? canvasOf(h, w) : canvasOf(w, h), g = t.getContext('2d');
      g.translate(t.width / 2, t.height / 2);
      g.rotate(turned * Math.PI / 2);
      g.drawImage(c, -w / 2, -h / 2);
      c = t;
    }
    var d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, out = [];
    for (var i = 0; i < d.length; i += 4) out.push(d[i] * .299 + d[i + 1] * .587 + d[i + 2] * .114);
    return { w: c.width, h: c.height, v: out };
  }
  /* Próg, który najlepiej dzieli punkty na ciemne i jasne (metoda Otsu) */
  function threshold(v) {
    var hist = [], sum = 0, i, dark = 0, darkSum = 0, best = -1, first = 128, last = 128;
    for (i = 0; i < 256; i++) hist.push(0);
    v.forEach(function (x) { x = Math.round(x); hist[x]++; sum += x; });
    for (i = 0; i < 255; i++) {
      dark += hist[i];
      darkSum += i * hist[i];
      if (!dark || dark === v.length) continue;
      var d = darkSum / dark - (sum - darkSum) / (v.length - dark), score = dark * (v.length - dark) * d * d;
      if (score > best) { best = score; first = last = i; } else if (score === best) last = i;
    }
    return (first + last) / 2 + .5;
  }
  function dots(maxW, maxH) {
    var p = grays(maxW, maxH), look = imageForm.look.value, light = +imageForm.light.value, black;
    var top = imageForm.levels.value - 1;  // najciemniejszy odcień
    var hdr = +imageForm.hdr.value;
    if (look === 'kreska' && hdr) p.v = Foto.boost(p.v, p.w, p.h, hdr);
    if (look === 'kreska' && top === 1) {
      var limit = threshold(p.v) - light * 1.2;
      black = p.v.map(function (x) { return +(x < limit); });
    } else if (look === 'kreska') {
      black = p.v.map(function (x) { return Math.round((1 - Math.min(1, Math.max(0, (x + light * 1.2) / 255))) * top); });
    } else black = Foto.dots(p.v, p.w, p.h, look, light, hdr, top + 1);
    return { w: p.w, h: p.h, black: black.map(function (x) { return inverted ? top - x : x; }) };
  }
  /* Tyle kolorów apli, ile odcieni ma obrazek, od białego do czarnego */
  function drawShades(levels, off) {
    var box = $('image-shades'), top = levels - 1, now = Math.round(shade * top);
    if (box.childNodes.length !== levels) {
      box.textContent = '';
      for (var i = 0; i < levels; i++) {
        var b = box.appendChild(el('button')), gray = Math.round(255 * (1 - i / top));
        b.type = 'button';
        b.dataset.shade = i / top;
        b.style.backgroundColor = 'rgb(' + gray + ',' + gray + ',' + gray + ')';
        b.title = Jezyk.t(i === 0 ? 'Biała' : i === top ? 'Czarna' : 'Szara, czerni: {0}%').replace('{0}', Math.round(100 * i / top));
        b.setAttribute('aria-label', b.title);
      }
    }
    Array.prototype.forEach.call(box.childNodes, function (b, i) {
      b.disabled = off;
      b.setAttribute('aria-pressed', i === now);
    });
  }
  /* Kładzie napis na zdjęciu. Przy zdjęciu niższym niż pełny kadr może wyjść nad nie albo pod nie: `at` to miejsce
     między samą górą (0) a samym dołem (100), a obrazek rośnie o tyle, ile napis wystaje. */
  function caption(p, text, side, at, band, top) {
    var tall = (text.lines.length - 1) * text.step + text.letter + 2 * text.air, out = Math.min(tall, side - p.h);
    var from = Math.round(-out + Math.max(0, p.h - tall + 2 * out) * at / 100), above = Math.max(0, -from);
    var beside = from >= p.h || from + tall <= 0;  // cały napis poza zdjęciem
    var ground = band ? Math.round(shade * top) : top;  // bez apli obok zdjęcia jest czarno
    var h = Math.min(side, Math.max(p.h, from + tall) + above), black = [], i;
    for (i = 0; i < p.w * h; i++) black.push(band ? ground : top);
    for (i = 0; i < p.w * p.h; i++) black[i + p.w * above] = p.black[i];
    if (band) for (i = p.w * (from + above); i < p.w * Math.min(h, from + above + tall); i++) black[i] = ground;
    // litery czarne na jasnym i białe na ciemnym; na samym zdjęciu z obwódką zawsze czarne, a bez niej zależnie od tego, co pod nimi
    var outline = imageForm.outline.checked, under = black.slice(p.w * (from + above), p.w * (from + above + tall));
    var dark = band || beside ? ground * 2 > top : !outline && under.reduce(function (a, b) { return a + b; }, 0) * 2 > top * under.length;
    write(black, p.w, h, text, from + above + text.air - text.cap, dark ? 0 : top, outline ? (dark ? top : 0) : null, top > 1);
    return { w: p.w, h: h, black: black };
  }
  /* Bajty jako napis, po kawałku: duży obrazek nie mieści się w argumentach jednego wywołania */
  function binary(bytes) {
    for (var out = '', i = 0; i < bytes.length; i += 8192) out += String.fromCharCode.apply(null, bytes.slice(i, i + 8192));
    return out;
  }
  function drawImage() {
    clearTimeout(drawTimer);
    drawTimer = 0;
    if (!photo) return;
    var side = +imageForm.side.value, levels = +imageForm.levels.value, bytes = [], i;
    var plain = photo === 'tekst', at = +imageForm.at.value, room = $('image-room');
    var p = plain ? null : dots(side, side), text = layout(side, plain ? side : p.w), tall = text.lines.length * text.step;
    function fit(height) {  // zostawia tyle wierszy, ile wejdzie w podaną wysokość
      text.most = Math.max(0, Math.floor(height / text.step));
      text.lost += text.lines.slice(text.most).join(' ').length;
      text.lines = text.lines.slice(0, text.most);
      tall = text.lines.length * text.step;
    }
    var band = !plain && imageForm.band.checked;
    // apla zasłania zdjęcie, więc tekst dostaje najwyżej jego połowę i całe wolne miejsce obok
    if (!plain) fit((band ? p.h / 2 : p.h) + side - p.h - 2 * text.pad);
    drawShades(levels, !band);
    imageForm.band.disabled = imageForm.outline.disabled = imageForm.look.disabled = imageForm.light.disabled = $('image-turn').disabled = $('image-invert').disabled = plain;
    imageForm.zoom.disabled = $('image-zoom-out').disabled = $('image-zoom-in').disabled = plain;
    imageForm.hdr.disabled = plain;
    $('image-text-up').disabled = plain || at <= 0;
    $('image-text-down').disabled = plain || at >= 100;
    if (plain) {
      p = { w: side, h: Math.min(side, Math.max(8, tall + 2 * text.pad)), black: [] };
      for (i = 0; i < p.w * p.h; i++) p.black.push(0);
      if (tall) write(p.black, p.w, p.h, text, Math.min(text.pad, p.h - tall), levels - 1, null, levels > 2);
    } else if (tall) p = caption(p, text, side, at, band, levels - 1);
    $('image-view').className = !plain && (view.w < photo.naturalWidth - .5 || view.h < photo.naturalHeight - .5) ? 'movable' : '';
    room.className = 'caption' + (text.lost ? ' bad' : '');
    room.textContent = (text.lost ? Jezyk.t('Nie zmieściło się znaków: {0}.').replace('{0}', text.lost) + ' ' : '') + Jezyk.t('Zmieści się znaków w wierszu: {0}, wierszy: {1}.').replace('{0}', text.columns).replace('{1}', text.most);
    var w = p.w, black = p.black;
    for (i = 0; i < w * p.h; i++) {
      if (levels > 2) { bytes.push(black[i]); continue; }
      if (i % 8 === 0) bytes.push(0);
      if (black[i]) bytes[bytes.length - 1] |= 128 >> i % 8;
    }
    paint($('image-view'), w, p.h, function (k) { return black[k]; }, levels, 256);
    ready = { w: w, h: p.h, levels: levels, bits: btoa(binary(bytes)) };
    $('image-ok').disabled = plain && !tall;
    clearTimeout(sizeTimer);
    imageInfo(Jezyk.t('Przeliczam obrazek'), false, true);
    sizeTimer = setTimeout(function () {
      var asked = ready;
      if (!asked) return;
      asked.long = frameLength();
      asked.strong = strong();
      asked.ways = ways.checked(imageForm);
      api('/api/image/size', asked).then(function (r) {
        if (asked !== ready) return;
        var big = r.parts > r.max;
        var stop = NO_WAY[r.way];  // wtedy czas nadawania nic by nie mówił
        $('image-ok').disabled = big || !!stop || plain && !tall;
        var time = (r.seconds < 60 ? r.seconds + ' s' : Math.ceil(r.seconds / 60) + ' min');
        imageInfo(w + 'x' + p.h + ', ' + Jezyk.t('ramek z treścią:') + ' ' + r.parts + (stop ? '. ' + stop :
          r.way === 'aprsis' ? '. ' + Jezyk.t('Radio nie nadaje: pójdzie tylko przez internet, co najmniej {0}.').replace('{0}', time) : ', ' + Jezyk.t('co najmniej {0} nadawania').replace('{0}', time)) +
          (big ? '. ' + Jezyk.t('Za dużo, najwięcej {0}: zmniejsz rozmiar albo liczbę stopni.').replace('{0}', r.max) : ''), big || !!stop);
      }, function (e) {
        if (asked !== ready) return;
        $('image-ok').disabled = true;
        imageInfo(e.message, true);
      });
    }, 250);
  }
  var NO_WAY = { wylaczone: Jezyk.t('Nadawanie jest wyłączone w Ustawieniach, obrazek nie pójdzie.'), brak: Jezyk.t('Brak połączenia z radiem i z APRS-IS.'),
    'tylko-radio': Jezyk.t('Ramki 512 i 1024 idą tylko przez radio, a radio nie nadaje. Wybierz krótsze.') };
  /* Numer długości ramek, jak PARTS w images.py */
  function frameLength() { return ['short', 'long', '256', '512', '1024'].indexOf(imageForm.frames.value); }
  function strong() { return imageForm.packing.value === 'mocna'; }
  function resetZoom() {
    imageForm.zoom.value = 100;
    centerX = centerY = .5;
  }
  var waiting = false;  // przy przeciąganiu najwyżej jedno przerysowanie na klatkę
  function redrawSoon() {
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(function () { waiting = false; drawImage(); });
  }
  /* Po serii szybkich kliknięć albo liter jedno przeliczenie; do tego czasu nie da się wysłać poprzedniej wersji */
  function drawLater() {
    if (!photo) return;
    clearTimeout(drawTimer);
    clearTimeout(sizeTimer);
    drawTimer = setTimeout(drawImage, 400);
    $('image-ok').disabled = true;
    imageInfo(Jezyk.t('Przeliczam obrazek'), false, true);
  }
  /* Przesuwa zdjęcie pod kadrem o dx, dy punktów obrazka (tak jak na ekranie, także po obróceniu) */
  function move(dx, dy) {
    if (!photo || photo === 'tekst') return;
    var x = [dx, dy, -dx, -dy][turned] * view.per, y = [dy, -dx, -dy, dx][turned] * view.per;
    centerX -= x / photo.naturalWidth;
    centerY -= y / photo.naturalHeight;
    redrawSoon();
  }
  function zoomBy(times) {
    if (!photo || photo === 'tekst') return;
    imageForm.zoom.value = Math.round(Math.min(800, Math.max(100, imageForm.zoom.value * times)));
    drawLater();
  }
  var held = null;  // gdzie ostatnio był wciśnięty kursor albo palec
  function grab(e) { held = { x: e.clientX, y: e.clientY }; }
  function drag(e) {
    if (!held || !ready) return;
    var per = ready.w / $('image-view').getBoundingClientRect().width;  // punktów obrazka na punkt ekranu
    move((e.clientX - held.x) * per, (e.clientY - held.y) * per);
    grab(e);
  }
  function drop() { held = null; }
  (function (c) {
    c.onmousedown = function (e) { if (e.button === 0) { e.preventDefault(); c.focus(); grab(e); } };
    window.addEventListener('mousemove', drag);
    window.addEventListener('mouseup', drop);
    c.addEventListener('touchstart', function (e) { if (c.className) grab(e.touches[0]); });
    c.addEventListener('touchmove', function (e) { if (held) { e.preventDefault(); drag(e.touches[0]); } }, { passive: false });
    c.addEventListener('touchend', drop);
    c.addEventListener('touchcancel', drop);
    c.addEventListener('wheel', function (e) {
      if (imageForm.zoom.disabled || !e.deltaY) return;
      e.preventDefault();
      zoomBy(e.deltaY < 0 ? 1.15 : 1 / 1.15);
    }, { passive: false });
    c.onkeydown = function (e) {
      var way = { ArrowLeft: [1, 0], Left: [1, 0], ArrowRight: [-1, 0], Right: [-1, 0], ArrowUp: [0, 1], Up: [0, 1], ArrowDown: [0, -1], Down: [0, -1] }[e.key];
      if (!way || !ready) return;
      e.preventDefault();
      var step = Math.max(1, ready.w / 16);
      move(way[0] * step, way[1] * step);
    };
  }($('image-view')));
  function closeImage() {
    clearTimeout(sizeTimer);
    clearTimeout(drawTimer);
    drawTimer = 0;
    wanted++;
    photo = ready = original = null;
    imageForm.file.value = '';
    $('image-dialog').hidden = true;
  }
  function markPick(picked) {
    Array.prototype.forEach.call($('image-dialog').querySelectorAll('.picks button[data-name]'), function (b) { b.setAttribute('aria-pressed', b === picked); });
  }
  function usePhoto(value) {
    photo = value;
    turned = 0;
    resetZoom();
    $('image-work').hidden = false;
    drawImage();
  }
  function loadPhoto(url, current, done) {
    var img = new Image();
    photo = ready = null;
    $('image-ok').disabled = true;
    imageInfo(Jezyk.t('Przeliczam obrazek'), false, true);
    img.onload = function () { done(); if (current()) usePhoto(img); };
    img.onerror = function () {
      done();
      if (!current()) return;
      $('image-work').hidden = true;
      imageInfo(Jezyk.t('Nie umiem otworzyć tego pliku. Wybierz obrazek PNG albo JPG.'), true);
    };
    img.src = url;
  }
  var wanted = 0;  // liczy się tylko ostatni wybór
  /* Biblioteka: oryginały wysłanych obrazków leżą na komputerze z radiem, na liście są miniatury */
  function showLibrary(list) {
    var box = $('image-library');
    box.textContent = '';
    $('image-library-part').hidden = !list.length;
    list.forEach(function (p) {
      var item = el('span'), b = el('button'), img = el('img'), name = encodeURIComponent(p.name);
      b.type = 'button';
      b.title = p.title;
      b.dataset.name = p.name;
      img.alt = p.title;
      img.src = '/api/thumb/' + name;
      b.appendChild(img);
      item.appendChild(b);
      item.appendChild(Pomoc.cross('image ' + p.name, Jezyk.t('Usuń z biblioteki'), function (x) {
        api('/api/library/delete', { name: p.name }).then(loadLibrary, Pomoc.failed(x));
      }));
      box.appendChild(item);
    });
  }
  function loadLibrary() { api('/api/library').then(showLibrary, function () { showLibrary([]); }); }  // starszy serwer jej nie ma
  $('image-library').onclick = function (e) {
    var b = e.target.closest('button[data-name]'), mine;
    if (!b) return;
    mine = ++wanted;
    markPick(b);
    imageForm.file.value = '';
    original = null;  // już jest w bibliotece
    loadPhoto('/api/library/' + encodeURIComponent(b.dataset.name), function () { return mine === wanted; }, function () {});
  };
  function base64Of(file) {
    return new Promise(function (done, fail) {
      var reader = new FileReader();
      reader.onload = function () { done(reader.result.slice(reader.result.indexOf(',') + 1)); };
      reader.onerror = function () { fail(new Error(Jezyk.t('Nie można odczytać pliku'))); };
      reader.readAsDataURL(file);
    });
  }
  function thumbnail(img) {
    var pw = img.naturalWidth, ph = img.naturalHeight, scale = Math.min(1, 96 / Math.max(pw, ph));
    var c = shrink(img, [0, 0, pw, ph], Math.max(1, Math.round(pw * scale)), Math.max(1, Math.round(ph * scale)));
    var url = c.toDataURL('image/jpeg', .8);
    return url.slice(url.indexOf(',') + 1);
  }
  function keep(file, img) {
    var thumb = thumbnail(img);
    return base64Of(file).then(function (data) { return api('/api/library', { title: file.name, data: data, thumb: thumb }); });
  }
  $('image-text').onclick = function () {
    wanted++;
    markPick(null);
    imageForm.file.value = '';
    original = ready = null;
    usePhoto('tekst');
    imageForm.caption.focus();
  };
  function open(peer) {
    markPick(null);
    imageForm.caption.value = '';
    imageTo = peer;
    wanted++;
    photo = ready = original = null;
    loadLibrary();
    turned = 0;
    inverted = false;
    $('image-invert').setAttribute('aria-pressed', false);
    imageForm.light.value = 0;
    imageForm.hdr.value = 50;
    resetZoom();
    restoreChoices();
    ways.show(imageForm, peer);
    $('image-title').textContent = Jezyk.t('Wyślij obrazek do {0}').replace('{0}', peer);
    $('image-work').hidden = true;
    $('image-ok').disabled = true;
    imageInfo(Jezyk.t('Rozmówca też musi używać aktualnego Eterion APRS.'));
    $('image-dialog').hidden = false;
    imageForm.file.focus();
  }
  function openWith(peer, file) { open(peer); useFile(file); }
  function useFile(file) {
    var mine = ++wanted;
    if (!file) return;
    var url = URL.createObjectURL(file);
    markPick(null);
    original = file;
    loadPhoto(url, function () { return mine === wanted; }, function () { URL.revokeObjectURL(url); });
  }
  imageForm.file.onchange = function () { useFile(this.files[0]); };
  /* Zdjęcie upuszczone na element, inaczej przeglądarka otworzyłaby je zamiast programu. Przeciągany tekst
     zostaje, jak był. `before` otwiera okienko, gdy jeszcze go nie ma. */
  function dropTarget(node, before) {
    function files(e) { return Array.prototype.indexOf.call(e.dataTransfer.types, 'Files') >= 0; }
    node.ondragover = function (e) { if (files(e)) e.preventDefault(); };
    node.ondrop = function (e) {
      if (!files(e)) return;
      e.preventDefault();
      var file = e.dataTransfer.files[0];
      if (!file) return;
      if (before) before();
      imageForm.file.value = '';  // żeby nazwa w polu nie myliła
      useFile(file);
    };
  }
  dropTarget($('image-dialog'));
  imageForm.caption.oninput = drawLater;
  // suwaki przeliczają obrazek dopiero po puszczeniu
  imageForm.font.onchange = imageForm.band.onchange = imageForm.outline.onchange = imageForm.side.onchange = imageForm.levels.onchange = imageForm.frames.onchange = imageForm.packing.onchange = imageForm.look.onchange = imageForm.light.onchange = imageForm.hdr.onchange = drawImage;
  // wybór drogi jest ten sam co pod polem depeszy i tak samo zapisuje się od razu
  imageForm.radio.onchange = imageForm.aprsis.onchange = function () {
    ways.save(imageTo, imageForm);
    drawImage();
  };
  $('image-shades').onclick = function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    shade = +b.dataset.shade;
    remember('shade', shade);
    drawImage();
  };
  function moveText(by) {
    imageForm.at.value = Math.max(0, Math.min(100, +imageForm.at.value + by));
    remember('at', +imageForm.at.value);
    drawLater();
  }
  $('image-text-up').onclick = function () { moveText(-5); };
  $('image-text-down').onclick = function () { moveText(5); };
  $('image-zoom-in').onclick = function () { zoomBy(1.25); };
  $('image-zoom-out').onclick = function () { zoomBy(.8); };
  $('image-turn').onclick = function () { turned = (turned + 1) % 4; drawImage(); };
  $('image-invert').onclick = function () { inverted = !inverted; this.setAttribute('aria-pressed', inverted); drawImage(); };
  $('image-close').onclick = closeImage;
  Pomoc.onEscape(4, function () { return !$('image-dialog').hidden; }, closeImage);
  $('image-dialog').querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    if (!ready || drawTimer) return;
    $('image-ok').disabled = true;
    var file = original, img = photo, mine = wanted;
    imageInfo(Jezyk.t('Wysyłam obrazek'), false, true);
    var sent = { to: imageTo, w: ready.w, h: ready.h, levels: ready.levels, long: frameLength(), strong: strong(), bits: ready.bits, digi: imageForm.digi.checked };
    ways.saved().then(function () { return api('/api/image', sent); })
      .then(function () {
        if (!file) { if (mine === wanted) closeImage(); return; }
        imageInfo(Jezyk.t('Wysłane. Zapisuję oryginał w bibliotece'));
        keep(file, img).then(function () { if (mine === wanted) closeImage(); }, function (e) {
          if (mine === wanted) imageInfo(Jezyk.t('Obrazek poszedł, ale oryginał nie zapisał się w bibliotece:') + ' ' + e.message, true);
        });
      }, function (e) { imageInfo(e.message, true); $('image-ok').disabled = false; });
  };

  return { open: open, openWith: openWith, dropTarget: dropTarget };
};
