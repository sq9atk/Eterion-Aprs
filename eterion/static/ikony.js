// Wybór ikony APRS: obie tablice symboli z polskimi nazwami i nakładką (cyfra albo litera na ikonie z tablicy dodatkowej).
// Na liście są tylko symbole z własnym rysunkiem; bez „|” i „~”, zastrzeżonych do sterowania TNC.
var Ikony = (function () {
  'use strict';
  var el = Pomoc.el, symbol = Pomoc.symbol;
  var BASIC = {
    '!': 'Policja', '#': 'Digi', '$': 'Telefon', '%': 'DX cluster', '&': 'Bramka KF', "'": 'Mały samolot', '(': 'Ruchoma stacja satelitarna',
    ')': 'Wózek inwalidzki', '*': 'Skuter śnieżny', '+': 'Czerwony Krzyż', ',': 'Skauci', '-': 'Dom', '.': 'Znak X', '/': 'Czerwona kropka',
    '0': 'Numer 0', '1': 'Numer 1', '2': 'Numer 2', '3': 'Numer 3', '4': 'Numer 4', '5': 'Numer 5', '6': 'Numer 6', '7': 'Numer 7',
    '8': 'Numer 8', '9': 'Numer 9', ':': 'Pożar', ';': 'Kemping', '<': 'Motocykl', '=': 'Pociąg', '>': 'Samochód', '?': 'Serwer plików',
    '@': 'Prognoza huraganu', A: 'Punkt pomocy', B: 'BBS', C: 'Kajak', E: 'Oko', F: 'Traktor', G: 'Siatka lokatorów', H: 'Hotel',
    I: 'Sieć TCP/IP', K: 'Szkoła', L: 'Komputer', M: 'Mac', N: 'Stacja NTS', O: 'Balon', P: 'Radiowóz', Q: 'Okręgi', R: 'Kamper',
    S: 'Prom kosmiczny', T: 'SSTV', U: 'Autobus', V: 'Telewizja ATV', W: 'Służba pogodowa', X: 'Śmigłowiec', Y: 'Żaglówka', Z: 'Windows',
    '[': 'Pieszy', '\\': 'Namierzanie (DF)', ']': 'Poczta', '^': 'Duży samolot', _: 'Stacja pogodowa', '`': 'Antena satelitarna',
    a: 'Karetka', b: 'Rower', c: 'Punkt dowodzenia', d: 'Remiza', e: 'Koń', f: 'Wóz strażacki', g: 'Lotnia, szybowiec', h: 'Szpital',
    i: 'Wyspa (IOTA)', j: 'Jeep', k: 'Pickup', l: 'Laptop', m: 'Mic-E', n: 'Węzeł', o: 'Centrum kryzysowe', p: 'Pies',
    q: 'Kwadrat lokatora', r: 'Maszt z anteną', s: 'Statek', t: 'Postój ciężarówek', u: 'Ciężarówka', v: 'Furgonetka', w: 'Wodociągi',
    x: 'X (Unix)', y: 'Dom z anteną Yagi', z: 'Schronienie'
  };
  var EXTRA = {
    '!': 'Zagrożenie', '#': 'Digi', '$': 'Bank, bankomat', '&': 'Bramka', "'": 'Miejsce wypadku', '(': 'Chmury', ')': 'Firenet',
    '*': 'Śnieg', '+': 'Kościół', ',': 'Skautki', '-': 'Dom z anteną KF', '.': 'Pozycja nieznana', '/': 'Punkt docelowy', '0': 'Kółko (EchoLink, IRLP)',
    '9': 'Stacja paliw', ':': 'Grad', ';': 'Park, piknik', '<': 'Ostrzeżenie (flaga)', '>': 'Samochód', '?': 'Informacja', '@': 'Huragan',
    A: 'Kwadrat', B: 'Zamieć', C: 'Straż przybrzeżna', D: 'Mżawka', E: 'Dym', F: 'Marznący deszcz', G: 'Przelotny śnieg', H: 'Zamglenie',
    I: 'Przelotny deszcz', J: 'Błyskawica', K: 'Kenwood', L: 'Latarnia morska', N: 'Boja', O: 'Rakieta', P: 'Parking',
    Q: 'Trzęsienie ziemi', R: 'Restauracja', S: 'Satelita', T: 'Burza', U: 'Słońce', V: 'Radiolatarnia VORTAC', W: 'Służba pogodowa',
    X: 'Apteka', '[': 'Chmura stropowa', '^': 'Samolot', _: 'Stacja pogodowa', '`': 'Deszcz', a: 'Romb (ARES)', b: 'Pył, piasek',
    c: 'Obrona cywilna', d: 'Spot DX', e: 'Deszcz ze śniegiem', f: 'Lej kondensacyjny', g: 'Ostrzeżenie o wichurze', h: 'Sklep',
    i: 'Ciekawe miejsce', j: 'Roboty', k: 'SUV', m: 'Tablica z liczbą', n: 'Trójkąt', o: 'Małe kółko', p: 'Częściowe zachmurzenie',
    r: 'Toalety', s: 'Statek z góry', t: 'Tornado', u: 'Ciężarówka', v: 'Furgonetka', w: 'Powódź', y: 'Skywarn', z: 'Schronienie', '{': 'Mgła'
  };

  // list: miejsce na ikony, now: podgląd wybranej, picked: co zrobić po kliknięciu ikony albo zmianie nakładki
  function picker(list, now, picked) {
    var value = '', overlay = null, buttons = [];
    function paint(b, table) {
      var code = table + b.dataset.symbol[1];
      b.dataset.symbol = code;
      b.title = (table === '/' ? BASIC : EXTRA)[code[1]] + ' (' + code + ')';
      b.textContent = '';
      b.appendChild(symbol(code));
    }
    function table() { return overlay.value || '\\'; }
    function repaint() {
      buttons.forEach(function (b) { if (b.dataset.symbol[0] !== '/') paint(b, table()); });
    }
    function mark() {
      now.textContent = '';
      now.appendChild(symbol(value));
      buttons.forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.symbol === value); });
    }
    function group(names, first) {
      var box = el('div', 'icons');
      // po kodach znaków, bo klucze-cyfry obiekt podaje przed innymi
      Object.keys(names).sort().forEach(function (ch) {
        var b = el('button');
        b.type = 'button';
        b.dataset.symbol = first + ch;
        paint(b, first);
        buttons.push(b);
        box.appendChild(b);
      });
      list.appendChild(box);
    }
    function sync() {
      if (!overlay) return;
      overlay.value = /[0-9A-Z]/.test(value[0]) ? value[0] : '';
      repaint();
    }
    function set(code) {
      value = code;
      mark();
      if (picked) picked(code);
    }
    function build() {
      if (overlay) return;
      list.appendChild(el('p', 'caption', 'Podstawowe'));
      group(BASIC, '/');
      var head = el('div', 'extra'), label = el('label', 'overlay', 'Nakładka (0-9,A-Z)');
      overlay = el('input');
      overlay.maxLength = 1;
      overlay.autocomplete = 'off';
      overlay.placeholder = 'brak';
      label.appendChild(overlay);
      head.appendChild(el('p', 'caption', 'Dodatkowe'));
      head.appendChild(label);
      list.appendChild(head);
      group(EXTRA, '\\');
      overlay.oninput = function () {
        overlay.value = overlay.value.toUpperCase().replace(/[^0-9A-Z]/g, '');
        repaint();
        if (value[0] === '/') mark(); else set(table() + value[1]);
      };
      list.onclick = function (e) {
        var b = e.target.closest('button');
        if (b) set(b.dataset.symbol);
      };
      sync();
      mark();
    }
    return {
      build: build,
      show: function (code) { value = code; sync(); mark(); },
      get value() { return value; }
    };
  }

  return { picker: picker };
})();
