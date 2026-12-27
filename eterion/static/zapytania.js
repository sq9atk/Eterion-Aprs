/* Okienko zapytań APRS: przyciski i odpowiedzi, które przyszły po zapytaniu. */
window.Zapytania = function (app) {
  var GENERAL = [
    ['APRS', 'Kto tu jest?', 'Wszystkie stacje w zasięgu odpowiadają pozycją'],
    ['IGATE', 'Gdzie są bramki internetowe?', 'Bramki (iGate) podają, ile przekazują'],
    ['WX', 'Jaka pogoda?', 'Stacje pogodowe nadają raport']
  ];
  var DIRECTED = [
    ['APRSP', 'Gdzie jesteś?', 'Prośba o pozycję'],
    ['APRSS', 'Jaki masz status?', 'Prośba o status'],
    ['APRSD', 'Kogo słyszysz?', 'Stacje odbierane bezpośrednio'],
    ['APRSH', 'Czy słyszysz…?', 'Czy słyszy stację wpisaną wyżej i kiedy'],
    ['APRSM', 'Masz dla mnie depesze?', 'Nada ponownie te, których nie potwierdziłem'],
    ['APRSO', 'Jakie masz obiekty?', 'Obiekty nadawane przez tę stację'],
    ['APRST', 'Jaką drogą mnie słyszysz?', 'Trasa ramki od Ciebie do tej stacji (to samo co ?PING?)']
  ];
  var LISTEN = 300, LIMIT = 50;  // ile sekund po zapytaniu zbieramy odpowiedzi i ile ich trzymamy
  function $(id) { return document.getElementById(id); }
  var el = app.el, asked = {}, target = '', sending = false;

  function info(f) { return f.raw.slice(f.raw.indexOf(':') + 1); }

  // Czy odebrana ramka może być odpowiedzią. Zwykłe beacony też tu trafią, bo niczym się nie różnią.
  function answers(f, to, codes) {
    var call = app.config().call;
    if (f.source === 'nadane' || f.sender === call) return false;
    if (to) return (f.sender === to || f.name === to) && (f.kind !== 'wiadomosc' || (f.to === call && !!f.text));
    if (f.source !== 'radio') return false;
    if (codes.APRS && ['pozycja', 'status', 'obiekt', 'pogoda'].indexOf(f.kind) >= 0) return true;
    if (codes.IGATE && info(f).charAt(0) === '<') return true;
    return !!codes.WX && (f.kind === 'pogoda' || !!f.weather);
  }

  function frame(f) {
    if (!app.config()) return;
    var now = Date.now() / 1000;
    Object.keys(asked).forEach(function (to) {
      var q = asked[to], codes = {}, open = false;
      Object.keys(q.codes).forEach(function (c) { if (now - q.codes[c] < LISTEN) codes[c] = open = true; });
      if (!open || !answers(f, to, codes)) return;
      q.list.unshift(f);
      q.list.length = Math.min(q.list.length, LIMIT);
      if (to === target && !$('query-dialog').hidden) drawAnswers();
    });
  }

  function drawAnswers() {
    var q = asked[target], list = $('query-answers');
    list.textContent = '';
    $('query-answers-title').textContent = !q ? '' : q.list.length ?
      (target ? 'Od ' + target + ' po zapytaniu (najnowsze u góry)' : 'Odebrane po zapytaniu (najnowsze u góry)') :
      'Czekam na odpowiedź, do 5 minut…';
    (q ? q.list : []).forEach(function (f) {
      var li = list.appendChild(el('li'));
      li.appendChild(el('b', '', app.clock(f.ts) + '  ' + f.name));
      li.appendChild(el('div', '', f.kind === 'wiadomosc' ? f.text : info(f)));
    });
  }

  function redraw() {
    var c = app.config();
    if (!c || $('query-dialog').hidden) return;
    var radio = c.direwolf.enabled;
    var note = !c.transmit ? 'Nadawanie jest wyłączone w Ustawieniach, więc o nic nie można zapytać.' :
      !radio && !target ? 'Zapytania ogólne działają tylko przez radio.' :
      !target ? 'Pytanie do wszystkich. Odpowiada wiele stacji naraz, więc każde wymaga drugiego kliknięcia i można je powtórzyć po 5 minutach.' : '';
    $('query-note').textContent = note;
    var off = !c.transmit || (!radio && !target) || sending;
    Array.prototype.forEach.call($('query-buttons').children, function (b) { b.disabled = off; });
  }

  function send(code) {
    sending = true;
    redraw();
    var to = target;
    $('query-status').textContent = 'Wysyłam…';
    app.api('/api/query', { code: code, to: to || null, heard: $('query-heard').value.trim(), digi: !to && $('query-digi').checked })
      .then(function (r) {
        var q = asked[to] || (asked[to] = { codes: {}, list: [] });
        q.codes[code] = Date.now() / 1000;
        $('query-status').textContent = 'Wysłano ' + r.info.replace(/^:.{9}:/, '');
        drawAnswers();
        $('query-title').scrollIntoView();  // odpowiedzi są nad przyciskami
      }, function (e) { $('query-status').textContent = e.message; $('query-title').scrollIntoView(); })
      .then(function () { sending = false; redraw(); });
  }

  function button(q, confirm) {
    var b = el('button'), label = q[1], timer = 0;
    b.type = 'button';
    var title = b.appendChild(el('b', '', label));
    b.appendChild(el('small', '', q[2] + ' · ?' + q[0] + (confirm ? '?' : '')));
    function reset() { clearTimeout(timer); timer = 0; title.textContent = label; b.classList.remove('armed'); }
    b.onclick = function () {
      if (!confirm) { send(q[0]); return; }
      if (timer) { reset(); send(q[0]); return; }
      title.textContent = 'Na pewno zapytać wszystkich?';
      b.classList.add('armed');
      timer = setTimeout(reset, 4000);
    };
    return b;
  }

  function open(name) {
    if (!app.config()) return;
    target = name || '';
    $('query-title').textContent = target ? 'Zapytaj ' + target : 'Zapytaj eter';
    $('query-digi-row').hidden = !!target;
    $('query-heard-row').hidden = !target;
    if (!$('query-heard').value) $('query-heard').value = app.config().call || '';
    $('query-status').textContent = '';
    var box = $('query-buttons');
    box.textContent = '';
    (target ? DIRECTED : GENERAL).forEach(function (q) { box.appendChild(button(q, !target)); });
    $('query-dialog').hidden = false;
    drawAnswers();
    redraw();
    $('query-close').focus();
    $('query-dialog').firstElementChild.scrollTop = 0;  // przycisk jest na dole, a czyta się od góry
  }

  function close() { $('query-dialog').hidden = true; }
  $('query-close').onclick = close;
  $('query-dialog').onkeydown = function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') { e.stopPropagation(); close(); }
  };
  $('ask-air').onclick = function () { open(''); };

  return { open: open, frame: frame, redraw: redraw };
};
