'use strict';
// Dźwięki: wiadomość, pakiet, nadawanie. Gra je program na tym komputerze (/tryb/dzwiek), nie przeglądarka,
// także gdy strona idzie z serwera. Ustawienia dotyczą tego komputera.
window.Dzwieki = function (env) {
  var KINDS = ['wiadomosc', 'pakiet', 'nadawanie'];
  var here = null, last = 0, waiting = null;
  var $ = function (id) { return document.getElementById(id); };
  var options = {};
  try { options = JSON.parse(localStorage.getItem('dzwieki')) || {}; } catch (e) { /* brak zapisanych */ }

  function on(kind) { return options[kind] !== false; }

  // Na komputerze, który nadaje przez radio, karta dźwiękowa idzie do radiostacji: dźwięk mógłby pójść w eter
  function radioHere() {
    var c = env.config();
    if (!here || here.mode === 'interfejs' || !c || !c.transmit || !c.direwolf.enabled) return false;
    return /^(127\.|localhost$|::1$)/.test(c.direwolf.host);
  }
  function card() { return options.karta === undefined ? !radioHere() : options.karta; }
  function speaker() { return !!options.glosniczek && here && here.speaker === 'gotowy'; }

  function send(kind) {
    var c = env.config();
    fetch('/tryb/dzwiek', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: kind, theme: c && c.theme, speaker: speaker() }) }).then(null, function () {});
  }

  function play(kind) {
    if (!here || !on(kind) || !(speaker() || (card() && here.player))) return;
    if (kind === 'pakiet') {
      // wiadomość przychodzi zaraz po swojej ramce: wtedy gra tylko jej dźwięk
      if (waiting || Date.now() - last < 500) return;
      waiting = setTimeout(function () { waiting = null; last = Date.now(); send(kind); }, 200);
      return;
    }
    if (kind === 'wiadomosc') { clearTimeout(waiting); waiting = null; }
    send(kind);
  }

  function draw() {
    KINDS.forEach(function (k) { $('dzwiek-' + k).checked = on(k); });
    $('dzwiek-karta').checked = card();
    var state = here ? here.speaker : 'brak';
    $('dzwiek-glosniczek-pole').hidden = state === 'brak';
    $('dzwiek-glosniczek').checked = !!options.glosniczek && state === 'gotowy';
    $('dzwiek-glosniczek').disabled = state !== 'gotowy';
    $('dzwiek-radio').hidden = !radioHere();
    var note = [];
    if (state === 'wymaga') note.push('Żeby włączyć głośniczek komputera, wpisz raz w terminalu: ' + here.command);
    if (here && !here.player) note.push('Brak programu paplay ani aplay, więc karta dźwiękowa nie zagra.');
    if (here && here.own.length) note.push('Grają Twoje pliki: ' + here.own.map(function (k) { return k + '.wav'; }).join(', ') + '.');
    $('dzwiek-info').textContent = note.join(' ');
  }

  function save() {
    localStorage.setItem('dzwieki', JSON.stringify(options));
    draw();
  }

  function ask() {
    fetch('/tryb/dzwiek', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) { if (s) { here = s; draw(); } }, function () {});
  }

  KINDS.concat('karta', 'glosniczek').forEach(function (k) {
    $('dzwiek-' + k).onchange = function () { options[k] = this.checked; save(); };
  });
  KINDS.forEach(function (k) { $('dzwiek-test-' + k).onclick = function () { send(k); }; });
  $('set-dzwieki').addEventListener('toggle', ask);
  ask();

  return { play: play, redraw: draw };
};
