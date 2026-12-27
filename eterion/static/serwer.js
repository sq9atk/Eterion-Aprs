'use strict';
// Obsługa komputera, na którym działa program: ponowne uruchamianie i podsłuch radia.
// Restart idzie do serwera (/api/serwer), a dźwięk gra program na komputerze, przy którym się siedzi (/tryb/podsluch).
window.Serwer = function (env) {
  var $ = function (id) { return document.getElementById(id); };
  var far = false, source = null, wanted = false, timer = 0;
  var bar = $('podsluch-poziom').firstChild, HINT = 'Podsłuch radia: na tym komputerze słychać to, co odbiera radio na serwerze';

  // --- podsłuch ---

  function drawLevel(value) { bar.style.transform = 'scaleX(' + value / 100 + ')'; }
  function drawButton() {
    $('podsluch').setAttribute('aria-pressed', wanted);
  }
  // opis na pasku jest krótki i w małym oknie znika, więc całość jest też w dymku
  function tell(text, bad) {
    $('podsluch-stan').textContent = text || 'wyłączony';
    $('podsluch').classList.toggle('blad', !!bad);
    $('podsluch').title = text || HINT;
  }
  function hang() {
    clearTimeout(timer);
    if (source) source.close();
    source = null;
    drawLevel(0);
  }
  function stop(problem) {
    wanted = false;
    hang();
    drawButton();
    tell(problem || '', !!problem);
  }
  function start(again) {  // again: grało i się urwało, więc próbujemy, aż użytkownik wyłączy
    var played = false;
    hang();
    wanted = true;
    drawButton();
    tell(again ? 'Łączę ponownie…' : 'Łączę…');
    source = new EventSource('/tryb/podsluch');
    source.addEventListener('poziom', function (e) {
      if (!played) tell('włączony');
      played = true;
      drawLevel(JSON.parse(e.data));
    });
    source.addEventListener('koniec', function (e) {
      var text = JSON.parse(e.data);
      if (!played && !again) { stop(text); return; }
      hang();
      tell(text + '. Próbuję ponownie…', true);
      timer = setTimeout(function () { start(true); }, 5000);
    });
    source.onerror = function () {
      if (source && source.readyState === 2) stop('Ten komputer ma starszą wersję Eteriona APRS, bez podsłuchu');
    };
  }
  $('podsluch').onclick = function () { if (wanted) stop(); else start(false); };

  // --- ponowne uruchamianie ---

  var KINDS = ['direwolf', 'program', 'komputer'], busy = false;
  // w trybie interfejs przyciski restartują tamten komputer, więc to mówią
  var NAMES = {
    direwolf: ['Zrestartuj Direwolfa', 'Zrestartuj zdalnego Direwolfa'],
    program: ['Zrestartuj Eteriona', 'Zrestartuj zdalnego Eteriona'],
    komputer: ['Zrestartuj komputer', 'Zrestartuj zdalny komputer']
  };
  function say(text) { $('serwer-stan').textContent = text; }

  function ask() {
    if (!$('set-serwer').open || busy) return;
    env.api('/api/serwer').then(function (s) {
      KINDS.forEach(function (k) {
        $('serwer-' + k).disabled = !!s[k];
        // pod przyciskiem tylko to, co trzeba wiedzieć: czemu nie działa albo że po restarcie program nie wstanie
        $('serwer-' + k + '-info').textContent = s[k] ? s[k] + '.' : (k === 'komputer' && !s.autostart
          ? 'Uwaga: „Uruchamiaj Eteriona przy starcie systemu” jest tam wyłączone, więc Eterion APRS sam nie wstanie.' : '');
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
      KINDS.forEach(function (k) { $('serwer-' + k).textContent = NAMES[k][on ? 1 : 0]; });
      $('serwer-nazwa').textContent = on ? 'Zdalny komputer z radiem' : 'Komputer z radiem';
      $('serwer-kto').textContent = on ? 'Przyciski dotyczą serwera, nie komputera, przy którym siedzisz.' : 'Przyciski dotyczą tego komputera.';
      stop();
      env.fit();
    }
  };
};
