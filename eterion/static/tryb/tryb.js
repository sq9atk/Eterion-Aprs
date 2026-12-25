(function () {
  'use strict';
  var form = document.getElementById('form'), f = form.elements, current = null, filled = false, busy = false, waiting = null;
  var go = location.search === '?czekam';  // strona czeka na panel, więc przejdź do niego sama
  function $(id) { return document.getElementById(id); }
  function text(id, value) { if ($(id).textContent !== value) $(id).textContent = value; }
  function api(path, data) {
    return fetch(path, data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : {})
      .then(function (r) {
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.error); return j; });
      }, function () { throw new Error('Program na tym komputerze nie odpowiada'); });
  }
  function mode() { return form.querySelector('[name=mode]:checked').value; }

  function drawForm() {
    var warning = '', on = current && current.engine, m = mode();
    $('ssh').hidden = m !== 'interfejs';
    if (on && m === 'interfejs') warning = 'Po przełączeniu ten komputer przestanie odbierać i nadawać przez swoje radio.';
    if (current && !on && m !== 'interfejs') warning = 'Program na tym komputerze połączy się z radiem według swoich ustawień. Jeśli ma włączoną radiolatarnię, nada ją po chwili.';
    text('warning', warning);
  }

  function draw(s) {
    var t = s.tunnel, first = !filled;
    current = s;
    window.wyglad(s.theme);
    if (first) {
      filled = true;
      form.querySelector('[value=' + s.mode + ']').checked = true;
      ['host', 'port', 'user', 'panel_port'].forEach(function (k) { if (s.ssh) f[k].value = s.ssh[k]; });
    }
    var kind = '', words = '';
    if (!s.ready) words = 'Wybierz, jak ma pracować ten komputer.';
    else if (s.mode === 'normalny') words = 'Teraz: normalnie.';
    else if (s.mode === 'serwer') words = 'Teraz: serwer. Tę stronę można zamknąć, program działa dalej.';
    else if (!t) words = 'Teraz: interfejs. Podaj dane serwera.';
    else {
      kind = t.state === 'polaczono' || t.state === 'laczenie' ? t.state : 'blad';
      words = t.text + (t.note ? '. ' + t.note : '');
    }
    text('state', words);
    $('state').className = kind;
    $('trust').hidden = !(t && t.state === 'nieznany');
    if (t) text('fingerprint', t.fingerprint);
    $('back').hidden = !(s.ready && (s.engine || (t && t.state === 'polaczono')));
    drawForm();
    if (go && !busy && !$('back').hidden) location.replace('/');
    if (first && t && t.state === 'haslo') f.password.focus();
  }

  function send(path, data) {
    busy = true;
    $('save').disabled = $('trust-yes').disabled = true;
    text('error', '');
    return api(path, data).then(function (s) {
      busy = false;
      if (s.restart) { waiting = s; text('state', 'Uruchamiam program ponownie…'); $('state').className = 'laczenie'; }
      else draw(s);
      return s;
    }, function (e) {
      busy = false;
      text('error', e.message);
    }).then(function (s) { $('save').disabled = $('trust-yes').disabled = false; return s; });
  }

  form.onchange = drawForm;
  form.onsubmit = function (e) {
    e.preventDefault();
    var m = mode();
    go = m !== 'serwer';
    send('/tryb/ustaw', {
      mode: m, password: f.password.value, remember: f.remember.checked,
      ssh: { host: f.host.value, port: f.port.value, user: f.user.value, panel_port: f.panel_port.value }
    }).then(function (s) {
      // okno programu (aprs-okno) zamyka się po tym tytule, serwer działa dalej
      if (s && !s.restart && m === 'serwer' && window.aprsOkno) closeSoon();
    });
  };
  function closeSoon() { setTimeout(function () { document.title = 'APRS-ZAMKNIJ'; }, 2500); }
  $('trust-yes').onclick = function () {
    go = true;
    send('/tryb/zaufaj', { fingerprint: $('fingerprint').textContent, password: f.password.value, remember: f.remember.checked });
  };
  function poll() {
    (busy ? Promise.resolve() : api('/tryb/stan').then(function (s) {
      if (busy || (waiting && s.boot === waiting.boot)) return;
      var restarted = !!waiting;
      waiting = null;
      draw(s);
      if (restarted && s.mode === 'serwer' && window.aprsOkno) closeSoon();
    }, function (e) {
      if (waiting) return;
      text('state', e.message);
      $('state').className = 'blad';
    })).then(function () { setTimeout(poll, 1000); });
  }
  poll();
}());
