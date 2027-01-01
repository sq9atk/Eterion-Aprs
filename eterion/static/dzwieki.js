'use strict';
// Dźwięki: wiadomość, biuletyn, pakiet, nadawanie. Gra je program na tym komputerze (/tryb/dzwiek), nie przeglądarka,
// także gdy strona idzie z serwera. Ustawienia dotyczą tego komputera. Przy zamkniętym oknie gra tlo.py: co ma grać,
// mówi options.tlo. Na stronie otwartej z telefonu (dostep.py) gra sam telefon, według własnych ustawień.
window.Dzwieki = function (env) {
  var KINDS = ['wiadomosc', 'biuletyn', 'pakiet', 'nadawanie'];
  var phone = document.documentElement.classList.contains('z-telefonu') && sounds();
  var here = phone ? { player: true, speaker: 'brak', own: [] } : null, last = 0, waiting = null;
  var $ = function (id) { return document.getElementById(id); };
  var options = {};
  try { options = JSON.parse(localStorage.getItem('dzwieki')) || {}; } catch (e) { /* brak zapisanych */ }

  // biuletyn dzwonił kiedyś razem z depeszą: dopóki nikt go nie przestawi, słucha jej ustawienia
  function on(kind) {
    if (phone && options[kind] === undefined) return kind === 'wiadomosc' || kind === 'biuletyn';  // ramek bywa kilka na sekundę
    return options[kind === 'biuletyn' && options.biuletyn === undefined ? 'wiadomosc' : kind] !== false;
  }

  // Dźwięk w przeglądarce telefonu. Przeglądarki pozwalają grać dopiero po pierwszym dotknięciu strony.
  function sounds() {
    var Context = window.AudioContext || window.webkitAudioContext, ctx = Context && new Context(), ready = {};
    if (!ctx) return null;
    function wake() { if (ctx.state !== 'running') ctx.resume(); }
    ['touchend', 'click', 'keydown'].forEach(function (e) { document.addEventListener(e, wake, true); });
    function load(kind) {
      return ready[kind] || (ready[kind] = fetch('/dzwieki/' + kind + '.wav').then(function (r) {
        if (!r.ok) throw new Error(kind);
        return r.arrayBuffer();
      }).then(function (data) {
        return new Promise(function (done, failed) { ctx.decodeAudioData(data, done, failed); });  // starsze Safari nie oddaje obietnicy
      }).catch(function () { ready[kind] = null; }));
    }
    return {
      play: function (kind) {
        wake();
        load(kind).then(function (buffer) {
          if (!buffer || ctx.state !== 'running') return;  // przed dotknięciem: bez nadrabiania zaległych dźwięków
          var source = ctx.createBufferSource();
          source.buffer = buffer;
          source.connect(ctx.destination);
          source.start(0);
        });
      }
    };
  }

  // Na komputerze, który nadaje przez radio, karta dźwiękowa idzie do radiostacji: dźwięk mógłby pójść w eter
  function radioHere() {
    var c = env.config();
    if (phone || !here || here.mode === 'interfejs' || !c || !c.transmit || !c.direwolf.enabled) return false;
    return /^(127\.|localhost$|::1$)/.test(c.direwolf.host);
  }
  function speaker() { return !!options.glosniczek && here && here.speaker === 'gotowy'; }

  function send(kind) {
    if (phone) return phone.play(kind);
    fetch('/tryb/dzwiek', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: kind, speaker: speaker() }) }).then(null, function () {});
  }

  function play(kind) {
    if (!here || !on(kind) || !(speaker() || here.player)) return;
    if (kind === 'pakiet') {
      // wiadomość przychodzi zaraz po swojej ramce: wtedy gra tylko jej dźwięk
      if (waiting || Date.now() - last < 500) return;
      waiting = setTimeout(function () { waiting = null; last = Date.now(); send(kind); }, 200);
      return;
    }
    if (kind === 'wiadomosc' || kind === 'biuletyn') { clearTimeout(waiting); waiting = null; }
    send(kind);
  }

  function draw() {
    KINDS.forEach(function (k) {
      $('dzwiek-' + k).checked = on(k);
      $('dzwiek-tlo-' + k).checked = !!(options.tlo && options.tlo[k]);
    });
    var state = here ? here.speaker : 'brak';
    $('dzwiek-wyjscie-pole').hidden = state === 'brak';  // bez głośniczka nie ma z czego wybierać
    $('dzwiek-wyjscie').value = speaker() ? 'glosniczek' : 'karta';
    $('dzwiek-wyjscie').options[1].disabled = state !== 'gotowy';
    $('dzwiek-radio').hidden = !radioHere() || !!speaker();
    var note = phone ? [Jezyk.t('Grają w tym urządzeniu, dopóki strona jest na ekranie. Po otwarciu strony dotknij jej raz, bo wcześniej przeglądarka nie pozwala grać.')] : [];
    if (state === 'wymaga') note.push(Jezyk.t('Żeby włączyć głośniczek komputera, wpisz raz w terminalu: {0}').replace('{0}', here.command));
    if (here && !here.player) note.push(Jezyk.t('Brak programu paplay ani aplay, więc karta dźwiękowa nie zagra.'));
    if (here && here.own.length) note.push(Jezyk.t('Grają Twoje pliki: {0}.').replace('{0}', here.own.map(function (k) { return k + '.wav'; }).join(', ')));
    $('dzwiek-info').textContent = note.join(' ');
  }

  function save(field) {
    Pomoc.later(field, 'dzwieki', JSON.stringify(options));
    draw();
  }

  function ask() {
    if (phone) return draw();
    fetch('/tryb/dzwiek', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) { if (s) { here = s; draw(); } }, function () {});
  }

  KINDS.forEach(function (k) {
    $('dzwiek-' + k).onchange = function () { options[k] = this.checked; if (k === 'wiadomosc' && options.biuletyn === undefined) options.biuletyn = !this.checked; save(this); };
    $('dzwiek-tlo-' + k).onchange = function () { (options.tlo = options.tlo || {})[k] = this.checked; save(this); };
  });
  $('dzwiek-wyjscie').onchange = function () { options.glosniczek = this.value === 'glosniczek'; save(this); };
  KINDS.forEach(function (k) { $('dzwiek-test-' + k).onclick = function () { send(k); }; });
  $('set-dzwieki').addEventListener('toggle', ask);
  ask();

  return { play: play, redraw: draw };
};
