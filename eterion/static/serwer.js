'use strict';
// Obsługa komputera, na którym działa program: ponowne uruchamianie i podsłuch radia.
// Restart idzie do serwera (/api/serwer), a dźwięk gra program na komputerze, przy którym się siedzi (/tryb/podsluch).
window.Serwer = function (env) {
  var $ = function (id) { return document.getElementById(id); };
  var far = false, source = null, wanted = false, timer = 0;
  var bar = $('podsluch-poziom').firstChild;

  // --- podsłuch ---

  function drawLevel(value) { bar.style.transform = 'scaleX(' + value / 100 + ')'; }
  function drawButton() {
    $('podsluch-graj').setAttribute('aria-pressed', wanted);
    $('podsluch-graj').textContent = wanted ? 'Nie słuchaj' : 'Słuchaj radia';
  }
  function hang() {
    clearTimeout(timer);
    if (source) source.close();
    source = null;
    drawLevel(0);
  }
  function stop(text) {
    wanted = false;
    hang();
    drawButton();
    $('podsluch-stan').textContent = text || '';
  }
  function start(again) {  // again: grało i się urwało, więc próbujemy, aż użytkownik wyłączy
    var played = false;
    hang();
    wanted = true;
    drawButton();
    $('podsluch-stan').textContent = again ? 'Łączę ponownie…' : 'Łączę…';
    source = new EventSource('/tryb/podsluch');
    source.addEventListener('poziom', function (e) {
      if (!played) $('podsluch-stan').textContent = 'Gra na tym komputerze';
      played = true;
      drawLevel(JSON.parse(e.data));
    });
    source.addEventListener('koniec', function (e) {
      var text = JSON.parse(e.data);
      if (!played && !again) { stop(text); return; }
      hang();
      $('podsluch-stan').textContent = text + '. Próbuję ponownie…';
      timer = setTimeout(function () { start(true); }, 5000);
    });
    source.onerror = function () {
      if (source && source.readyState === 2) stop('Ten komputer ma starszą wersję Eteriona, bez podsłuchu');
    };
  }
  $('podsluch-graj').onclick = function () { if (wanted) stop(); else start(false); };

  // --- ponowne uruchamianie ---

  var KINDS = ['direwolf', 'program', 'komputer'], hints = {}, busy = false;
  KINDS.forEach(function (k) { hints[k] = $('serwer-' + k + '-info').textContent; });
  function say(text) { $('serwer-stan').textContent = text; }

  function ask() {
    if (!$('set-serwer').open || busy) return;
    env.api('/api/serwer').then(function (s) {
      KINDS.forEach(function (k) {
        $('serwer-' + k).disabled = !!s[k];
        $('serwer-' + k + '-info').textContent = s[k] ? s[k] + '.' : hints[k] + (k === 'komputer' && !s.autostart
          ? ' Uwaga: „Startuj z systemem” jest tam wyłączone, więc Eterion sam nie wstanie.' : '');
      });
    }, function (e) { say(e.message); });
  }

  // Czeka, aż odpowie program uruchomiony od nowa
  function wait(boot, left) {
    fetch('/api/state', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (s) {
      if (s.boot === boot) throw new Error('jeszcze stary');
      location.reload();
    }).catch(function () {
      if (left) { setTimeout(function () { wait(boot, left - 1); }, 3000); return; }
      busy = false;
      say('Program nadal się nie odzywa. Sprawdź tamten komputer.');
      ask();
    });
  }

  function restart(kind) {
    if (busy) return;
    say('Wysyłam polecenie…');
    env.api('/api/serwer', { what: kind }).then(function (s) {
      if (kind === 'direwolf') { say('Direwolf uruchamia się ponownie.'); return; }
      busy = true;
      KINDS.forEach(function (k) { $('serwer-' + k).disabled = true; });
      say(kind === 'komputer' ? 'Komputer uruchamia się ponownie. Strona odświeży się sama.' : 'Program uruchamia się ponownie…');
      wait(s.boot, kind === 'komputer' ? 200 : 30);
    }, function (e) { say(e.message); });
  }
  KINDS.forEach(function (k) { env.twice($('serwer-' + k), 'Na pewno?', function () { restart(k); }); });
  $('set-serwer').addEventListener('toggle', ask);

  return {
    remote: function (on) {
      if (on === far) return;
      far = on;
      $('podsluch').hidden = !on;
      $('serwer-kto').textContent = on ? 'Przyciski dotyczą serwera, nie komputera, przy którym siedzisz.' : 'Przyciski dotyczą tego komputera.';
      if (!on) stop();
    }
  };
};
