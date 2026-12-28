'use strict';
// Okienko wysyłania obrazka: wybór, zmniejszanie do czarnych i białych punktów, napisy (litery z czcionka.js), wysłanie.
window.Wysylka = function () {
  var $ = Pomoc.$, el = Pomoc.el, api = Pomoc.api, choice = Pomoc.choice, paint = Pomoc.paint;
  var imageForm = (function (f) {
    return { caption: f.caption, file: f.file, light: f.light, hdr: f.hdr, zoom: f.zoom, digi: f.digi,
      font: choice(f.font), place: choice(f.place), side: choice(f.side), look: choice(f.look),
      levels: choice(f.levels), frames: choice(f.frames), packing: choice(f.packing) };
  }($('image-dialog').querySelector('form').elements));
  /* Wybory nadawcy zostają na następny raz (localStorage, a przez widok.js także po zamknięciu programu) */
  var KEPT = ['side', 'look', 'font', 'place', 'levels', 'frames', 'packing'];
  function keepChoices(e) {
    if (KEPT.indexOf(e.target.name) < 0 && e.target.name !== 'digi') return;
    var kept = restored();
    kept[e.target.name] = e.target.name === 'digi' ? e.target.checked : e.target.value;
    localStorage.setItem('obrazek', JSON.stringify(kept));
  }
  function restored() {
    try { return JSON.parse(localStorage.getItem('obrazek')) || {}; } catch (error) { return {}; }
  }
  function restoreChoices() {
    var kept = restored();
    KEPT.forEach(function (name) { if (kept[name]) imageForm[name].value = kept[name]; });
    imageForm.digi.checked = !!kept.digi;
  }
  $('image-dialog').addEventListener('change', keepChoices);
  var photo = null, turned = 0, inverted = false, ready = null, sizeTimer = 0, imageTo = null;
  var original = null;  // własny plik do zapisania w bibliotece po wysłaniu; gotowe obrazki i sam tekst zostają bez niego
  var centerX = .5, centerY = .5;  // środek kadru jako część szerokości i wysokości zdjęcia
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
  /* Tekst literami z punktów: wiersze, które się mieszczą, i liczba znaków, które się nie zmieściły */
  function layout(side) {
    var big = imageForm.font.value === 'duza', font = CZCIONKA[big ? 'zwykla' : imageForm.font.value], zoom = big ? 2 : 1;
    var step = (font.h + (font.h > 6 ? 1 : 0)) * zoom, columns = Math.floor(side / (font.w * zoom)), lines = [], line = '';
    var most = Math.floor(side / step);
    imageForm.caption.value.split(/\s+/).forEach(function (word) {
      if (!word) return;
      if (line && line.length + 1 + word.length > columns) { lines.push(line); line = ''; }
      line += (line ? ' ' : '') + word;
      while (line.length > columns) { lines.push(line.slice(0, columns)); line = line.slice(columns); }
    });
    if (line) lines.push(line);
    return { font: font, zoom: zoom, step: step, columns: columns, most: most, lines: lines.slice(0, most), lost: lines.slice(most).join(' ').length };
  }
  function write(black, w, h, text, top, ink) {
    var font = text.font, zoom = text.zoom, dots = [];
    text.lines.forEach(function (line, n) {
      var left = Math.floor((w - line.length * font.w * zoom + zoom) / 2);
      line.split('').forEach(function (c, k) {
        var at = CZCIONKA.znaki.indexOf(c === ' ' ? c : CZCIONKA.znaki.indexOf(c) < 0 ? '?' : c) * font.h * 2;
        for (var y = 0; at >= 0 && y < font.h * zoom; y++) {
          var row = parseInt(font.rows.substr(at + Math.floor(y / zoom) * 2, 2), 16);
          for (var x = 0; x < font.w * zoom; x++) {
            if (row >> (font.w - 1 - Math.floor(x / zoom)) & 1) dots.push([left + k * font.w * zoom + x, top + n * text.step + y]);
          }
        }
      });
    });
    function put(x, y, value) { if (x >= 0 && y >= 0 && x < w && y < h) black[y * w + x] = value; }
    dots.forEach(function (d) {  // biała obwódka, żeby litery było widać na ciemnym tle
      for (var i = 0; i < 9; i++) put(d[0] + i % 3 - 1, d[1] + Math.floor(i / 3) - 1, 0);
    });
    dots.forEach(function (d) { put(d[0], d[1], ink); });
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
  function drawImage() {
    if (!photo) return;
    var side = +imageForm.side.value, levels = +imageForm.levels.value, text = layout(side), tall = text.lines.length * text.step, p, bytes = [], i;
    var plain = photo === 'tekst', place = imageForm.place.value, room = $('image-room');
    var under = !plain && place === 'pod' && tall > 0;
    function fit(height) {  // zostawia tyle wierszy, ile wejdzie w podaną wysokość
      text.most = Math.floor(height / text.step);
      text.lost += text.lines.slice(text.most).join(' ').length;
      text.lines = text.lines.slice(0, text.most);
      tall = text.lines.length * text.step;
    }
    if (!plain && place === 'pod') fit(side / 2);  // obrazek ma zostać widoczny, więc tekst dostaje najwyżej połowę
    imageForm.place.disabled = imageForm.look.disabled = imageForm.light.disabled = $('image-turn').disabled = $('image-invert').disabled = plain;
    imageForm.zoom.disabled = $('image-zoom-out').disabled = $('image-zoom-in').disabled = plain;
    imageForm.hdr.disabled = plain;
    if (plain) {
      p = { w: side, h: Math.min(side, Math.max(8, tall + 1)), black: [] };
      for (i = 0; i < p.w * p.h; i++) p.black.push(0);
    } else p = dots(side, under ? side - tall : side);
    $('image-view').className = !plain && (view.w < photo.naturalWidth - .5 || view.h < photo.naturalHeight - .5) ? 'movable' : '';
    if (!plain && place !== 'pod') fit(p.h);
    room.className = 'caption' + (text.lost ? ' bad' : '');
    room.textContent = (text.lost ? 'Nie zmieściło się znaków: ' + text.lost + '. ' : '') + 'Zmieści się znaków w wierszu: ' + text.columns + ', wierszy: ' + text.most + '.';
    if (under) {  // obrazek na środku, tekst na białym pasku pod nim
      var wide = { w: side, h: p.h + tall, black: [] }, shift = Math.floor((side - p.w) / 2);
      for (i = 0; i < wide.w * wide.h; i++) wide.black.push(0);
      for (i = 0; i < p.w * p.h; i++) wide.black[Math.floor(i / p.w) * side + shift + i % p.w] = p.black[i];
      p = wide;
    }
    if (tall) write(p.black, p.w, p.h, text, plain || place === 'gora' ? Math.min(1, p.h - tall) : place === 'srodek' ? Math.floor((p.h - tall) / 2) : p.h - tall + (text.step > text.font.h * text.zoom ? 1 : 0), levels - 1);
    var w = p.w, black = p.black;
    for (i = 0; i < w * p.h; i++) {
      if (levels > 2) { bytes.push(black[i]); continue; }
      if (i % 8 === 0) bytes.push(0);
      if (black[i]) bytes[bytes.length - 1] |= 128 >> i % 8;
    }
    paint($('image-view'), w, p.h, function (k) { return black[k]; }, levels, 256);
    ready = { w: w, h: p.h, levels: levels, bits: btoa(String.fromCharCode.apply(null, bytes)) };
    $('image-ok').disabled = plain && !tall;
    clearTimeout(sizeTimer);
    imageInfo('Przeliczam obrazek', false, true);
    sizeTimer = setTimeout(function () {
      var asked = ready;
      if (!asked) return;
      asked.long = frameLength();
      asked.strong = strong();
      api('/api/image/size', asked).then(function (r) {
        if (asked !== ready) return;
        var big = r.parts > r.max;
        var stop = NO_WAY[r.way];  // wtedy czas nadawania nic by nie mówił
        $('image-ok').disabled = big || !!stop || plain && !tall;
        var time = (r.seconds < 60 ? r.seconds + ' s' : Math.ceil(r.seconds / 60) + ' min');
        imageInfo(w + 'x' + p.h + ', ramek z treścią: ' + r.parts + (stop ? '. ' + stop :
          r.way === 'aprsis' ? '. Radio nie nadaje: pójdzie tylko przez internet, co najmniej ' + time + '.' : ', co najmniej ' + time + ' nadawania') +
          (big ? '. Za dużo, najwięcej ' + r.max + ': zmniejsz rozmiar albo liczbę stopni.' : ''), big || !!stop);
      }, function (e) { if (asked === ready) imageInfo(e.message, true); });
    }, 250);
  }
  var NO_WAY = { wylaczone: 'Nadawanie jest wyłączone w Ustawieniach, obrazek nie pójdzie.', brak: 'Brak połączenia z radiem i z APRS-IS.',
    'tylko-radio': 'Ramki 512 i 1024 idą tylko przez radio, a radio nie nadaje. Wybierz krótsze.' };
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
    redrawSoon();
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
    imageInfo('Przeliczam obrazek', false, true);
    img.onload = function () { done(); if (current()) usePhoto(img); };
    img.onerror = function () {
      done();
      if (!current()) return;
      $('image-work').hidden = true;
      imageInfo('Nie umiem otworzyć tego pliku. Wybierz obrazek PNG albo JPG.', true);
    };
    img.src = url;
  }
  var wanted = 0, drawing = false;  // liczy się tylko ostatni wybór; drawing: ustawienia zmienił gotowy rysunek
  function fillPicks() {
    var first = el('button', '', 'Sam tekst');
    first.type = 'button';
    first.dataset.name = '';
    $('image-picks').appendChild(first);
    OBRAZKI.forEach(function (p) {
      var b = el('button'), img = el('img');
      b.type = 'button';
      b.title = p[1];
      b.dataset.name = p[0];
      img.alt = p[1];
      img.src = '/obrazki/' + p[0] + '.png';
      b.appendChild(img);
      $('image-picks').appendChild(b);
    });
  }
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
      item.appendChild(Pomoc.cross('image ' + p.name, 'Usuń z biblioteki', function (x) {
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
      reader.onerror = function () { fail(new Error('Nie można odczytać pliku')); };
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
  $('image-picks').onclick = function (e) {
    var b = e.target.closest('button'), mine = ++wanted;
    if (!b) return;
    markPick(b);
    imageForm.file.value = '';
    original = null;
    imageForm.look.value = 'kreska';
    imageForm.hdr.value = 0;  // gotowy rysunek jest już czysty
    drawing = true;
    imageForm.light.value = 0;
    if (b.dataset.name) loadPhoto('/obrazki/' + b.dataset.name + '.png', function () { return mine === wanted; }, function () {});
    else { ready = null; usePhoto('tekst'); imageForm.caption.focus(); }
  };
  function open(peer) {
    if (!$('image-picks').firstChild) fillPicks();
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
    drawing = false;
    $('image-title').textContent = 'Wyślij obrazek do ' + peer;
    $('image-work').hidden = true;
    $('image-ok').disabled = true;
    imageInfo('Rozmówca też musi używać aktualnego Eterion APRS.');
    $('image-dialog').hidden = false;
    $('image-picks').firstChild.focus();
  }
  function useFile(file) {
    var mine = ++wanted;
    if (!file) return;
    if (drawing) {  // po gotowym rysunku własne zdjęcie wraca do zwykłych ustawień
      imageForm.look.value = 'zdjecie';
      imageForm.hdr.value = 50;
      drawing = false;
    }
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
  imageForm.caption.oninput = imageForm.font.onchange = imageForm.place.onchange = imageForm.side.onchange = imageForm.levels.onchange = imageForm.frames.onchange = imageForm.packing.onchange = imageForm.look.onchange = imageForm.light.oninput = imageForm.hdr.oninput = drawImage;
  $('image-zoom-in').onclick = function () { zoomBy(1.25); };
  $('image-zoom-out').onclick = function () { zoomBy(.8); };
  $('image-turn').onclick = function () { turned = (turned + 1) % 4; drawImage(); };
  $('image-invert').onclick = function () { inverted = !inverted; this.setAttribute('aria-pressed', inverted); drawImage(); };
  $('image-close').onclick = closeImage;
  Pomoc.onEscape(4, function () { return !$('image-dialog').hidden; }, closeImage);
  $('image-dialog').querySelector('form').onsubmit = function (e) {
    e.preventDefault();
    if (!ready) return;
    $('image-ok').disabled = true;
    var file = original, img = photo, mine = wanted;
    imageInfo('Wysyłam obrazek', false, true);
    api('/api/image', { to: imageTo, w: ready.w, h: ready.h, levels: ready.levels, long: frameLength(), strong: strong(), bits: ready.bits, digi: imageForm.digi.checked })
      .then(function () {
        if (!file) { if (mine === wanted) closeImage(); return; }
        imageInfo('Wysłane. Zapisuję oryginał w bibliotece');
        keep(file, img).then(function () { if (mine === wanted) closeImage(); }, function (e) {
          if (mine === wanted) imageInfo('Obrazek poszedł, ale oryginał nie zapisał się w bibliotece: ' + e.message, true);
        });
      }, function (e) { imageInfo(e.message, true); $('image-ok').disabled = false; });
  };

  return { open: open, dropTarget: dropTarget };
};
