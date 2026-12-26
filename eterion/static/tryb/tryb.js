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
    else if (s.mode === 'serwer') words = 'Teraz: serwer. To okno możesz zamknąć, program działa dalej w tle. Okno otworzy znowu ikona „Eterion APRS”.';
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

  function search() {
    var button = this, list = $('found');
    button.disabled = true;
    list.textContent = '';
    text('search-info', 'Szukam…');
    api('/tryb/szukaj', {}).then(function (r) {
      text('search-info', r.servers.length ? 'Kliknij serwer, żeby wpisać jego dane:'
        : 'Nic nie znalazłem. Serwer musi być w tej samej sieci, mieć Eteriona APRS 0.56.0 lub nowszego w trybie „Jako serwer”, a zapora nie może blokować portu UDP 8073.');
      r.servers.forEach(function (s) {
        var b = document.createElement('button'), name = document.createElement('b'), where = document.createElement('small');
        b.type = 'button';
        name.textContent = s.name;
        where.textContent = s.host + ', port SSH ' + s.port;
        b.appendChild(name);
        b.appendChild(where);
        b.onclick = function () {
          ['host', 'port', 'panel_port'].forEach(function (k) { f[k].value = s[k]; });
          (f.user.value ? f.password : f.user).focus();
        };
        list.appendChild(b);
      });
    }, function (e) { text('search-info', e.message); }).then(function () { button.disabled = false; });
  }
  $('search').onclick = search;
  form.onchange = drawForm;
  form.onsubmit = function (e) {
    e.preventDefault();
    var m = mode();
    go = m !== 'serwer';
    send('/tryb/ustaw', {
      mode: m, password: f.password.value, remember: f.remember.checked,
      ssh: { host: f.host.value, port: f.port.value, user: f.user.value, panel_port: f.panel_port.value }
    });
  };
  $('trust-yes').onclick = function () {
    go = true;
    send('/tryb/zaufaj', { fingerprint: $('fingerprint').textContent, password: f.password.value, remember: f.remember.checked });
  };
  function poll() {
    (busy ? Promise.resolve() : api('/tryb/stan').then(function (s) {
      if (busy || (waiting && s.boot === waiting.boot)) return;
      waiting = null;
      draw(s);
    }, function (e) {
      if (waiting) return;
      text('state', e.message);
      $('state').className = 'blad';
    })).then(function () { setTimeout(poll, 1000); });
  }
  poll();
}());
