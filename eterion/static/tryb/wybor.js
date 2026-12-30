// Wybór trybu pracy: jedno okienko, to samo w panelu (app.js) i na stronie /tryb/ (przed startem i bez połączenia).
// Kliknięcie trybu od razu go zmienia. Pola pokazują się tylko dla interfejsu: gdy brakuje danych, coś jest nie tak
// albo ktoś rozwinie je strzałką na belce.
// Plik jest zawsze z tego komputera, więc zna jego program, także gdy panel idzie ze starszego serwera.
function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
window.WyborTrybu = function (box, done) {
  'use strict';
  var MODES = [
    ['normalny', tr('Lokalnie'), tr('Radiostacja na tym komputerze')],
    ['serwer', tr('Jako serwer'), tr('Podpięta radiostacja, sterowany z innego Eteriona w sieci lokalnej')],
    ['interfejs', tr('Jako interfejs'), tr('Podpięcie do innego Eteriona w sieci lokalnej, który ma radiostację')]
  ];
  // wanted: true i false to pola rozwinięte i zwinięte ręcznie, null zostawia to programowi
  var now = null, going = false, busy = false, opened = false, wanted = null, timer = 0, problem = '', picks = {}, f = {};

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function button(cls, text, click) {
    var b = el('button', cls, text);
    b.type = 'button';
    b.onclick = click;
    return b;
  }
  function field(name, label, cls, value) {
    var l = el('label', cls, label + ' '), i = l.appendChild(el('input'));
    i.name = name;
    i.autocomplete = 'off';
    if (value) i.placeholder = value;
    f[name] = i;
    return l;
  }
  function say(e, text) { if (e.textContent !== text) e.textContent = text; }
  function api(path, data) {
    return fetch(path, data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : { cache: 'no-store' })
      .then(function (r) {
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.error); return j; });
      }, function () { throw new Error(tr('Program na tym komputerze nie odpowiada')); });
  }

  // --- budowa ---

  box.classList.add('wybor');
  MODES.forEach(function (m) {
    var b = picks[m[0]] = box.appendChild(button('tryb', '', function () { choose(m[0]); }));
    b.dataset.mode = m[0];
    b.appendChild(el('b', '', m[1]));
    b.appendChild(el('small', '', m[2]));
  });
  var bar = box.insertBefore(el('div', 'belka'), picks.interfejs);
  bar.appendChild(picks.interfejs);
  var fold = bar.appendChild(button('rozwin', '', function () {
    if (!now) return;
    wanted = form.hidden;
    draw(now);
  }));
  fold.title = tr('Dane serwera');
  fold.setAttribute('aria-label', tr('Dane serwera'));
  fold.setAttribute('aria-expanded', 'false');
  var state = box.appendChild(el('p', 'stan'));
  state.setAttribute('role', 'status');

  var trust = box.appendChild(el('div', 'zaufaj'));
  trust.appendChild(el('p', '', tr('Pierwsze połączenie. Sprawdź, czy odcisk klucza zgadza się z serwerem:')));
  var fingerprint = trust.appendChild(el('code'));
  trust.appendChild(el('p', 'hint', tr('Na serwerze pokaże go: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub. W domowej sieci zwykle wystarczy zaufać.')));
  trust.appendChild(button('main', tr('Ufam, połącz'), function () {
    send('/tryb/zaufaj', { fingerprint: fingerprint.textContent, password: f.password.value, remember: f.remember.checked });
  }));

  var form = box.appendChild(el('form', 'dane'));
  form.noValidate = true;
  var search = form.appendChild(button('szukaj', tr('Szukaj w sieci'), find));
  var info = form.appendChild(el('p', 'hint')), found = form.appendChild(el('div', 'znalezione'));
  info.setAttribute('role', 'status');
  var pair = form.appendChild(el('div', 'pair'));
  pair.appendChild(field('host', tr('Adres serwera'), '', '192.168.1.10'));
  pair.appendChild(field('port', tr('Port SSH'), 'krotkie', '22'));
  pair = form.appendChild(el('div', 'pair'));
  pair.appendChild(field('user', tr('Użytkownik na serwerze')));
  pair.appendChild(field('panel_port', tr('Port panelu'), 'krotkie', '8073'));
  form.appendChild(field('password', tr('Hasło SSH (puste, jeśli logujesz się kluczem)')));
  f.password.type = 'password';
  var check = form.appendChild(el('label', 'check'));
  f.remember = check.appendChild(el('input'));
  f.remember.type = 'checkbox';
  f.remember.name = 'remember';
  check.appendChild(document.createTextNode(' ' + tr('Załóż klucz, żeby następnym razem nie pytać o hasło')));
  form.appendChild(el('button', 'main', tr('Połącz')));
  form.onsubmit = function (e) {
    e.preventDefault();
    connect({ host: f.host.value, port: f.port.value, user: f.user.value, panel_port: f.panel_port.value });
  };

  // --- działanie ---

  function choose(mode) {
    if (busy || !now) return;
    problem = '';
    var same = now.ready && now.mode === mode;
    if (mode === 'interfejs') {
      if (same || !now.ssh) {  // jeszcze nie ma dokąd albo ktoś chce zmienić serwer
        wanted = true;
        draw(now);
        f.host.focus();
      } else connect(now.ssh);
      return;
    }
    wanted = null;
    if (same) return done(now);
    send('/tryb/ustaw', { mode: mode });
  }
  function connect(ssh) {
    send('/tryb/ustaw', { mode: 'interfejs', ssh: ssh, password: f.password.value, remember: f.remember.checked });
  }
  function send(path, data) {
    busy = going = true;
    problem = '';
    lock();
    show('laczenie', data.mode === 'interfejs' || !data.mode ? tr('Łączę…') : tr('Przełączam…'));
    api(path, data).then(function (s) { busy = false; wanted = null; draw(s); }, function (e) {
      busy = going = false;
      show('blad', problem = e.message);  // zostaje do następnego kliknięcia
    }).then(function () { lock(); poll(); });
  }
  function lock() {
    Array.prototype.forEach.call(box.querySelectorAll('button'), function (b) { b.disabled = busy; });
  }
  function show(kind, text) {
    state.className = 'stan ' + kind;
    say(state, text);
  }

  function draw(s) {
    var t = s.mode === 'interfejs' ? s.tunnel : null, link = t && t.state, first = !now;
    if (first && s.ssh) ['host', 'port', 'user', 'panel_port'].forEach(function (k) { f[k].value = s.ssh[k]; });
    now = s;
    MODES.forEach(function (m) {
      var on = s.ready && s.mode === m[0];
      picks[m[0]].classList.toggle('teraz', on);
      picks[m[0]].setAttribute('aria-pressed', on);
    });
    if (going && s.ready && (s.mode !== 'interfejs' || link === 'polaczono')) {
      going = false;
      f.password.value = '';
      return done(s);
    }
    if (problem) show('blad', problem);
    else if (t && link !== 'nieznany') show(link === 'polaczono' || link === 'laczenie' ? link : 'blad', t.text + (t.note ? '. ' + t.note : ''));
    else show('', '');  // o nieznanym serwerze mówi część z odciskiem klucza
    trust.hidden = link !== 'nieznany';
    if (t) say(fingerprint, t.fingerprint);
    // gdy serwer nie odpowiada albo pyta o hasło, pola są od razu pod ręką
    var fields = wanted === null ? s.mode === 'interfejs' && (!t || link === 'haslo' || link === 'blad' || link === 'zmieniony') : wanted;
    if (form.hidden && fields && link === 'haslo') setTimeout(function () { f.password.focus(); }, 0);
    form.hidden = !fields;
    fold.setAttribute('aria-expanded', fields);
  }

  function find() {
    search.disabled = true;
    found.textContent = '';
    say(info, tr('Szukam…'));
    api('/tryb/szukaj', {}).then(function (r) {
      say(info, r.servers.length ? tr('Kliknij serwer, żeby wpisać jego dane:')
        : tr('Nic nie znalazłem. Serwer musi być w tej samej sieci i w trybie „Jako serwer”, a zapora nie może blokować portu UDP 8073.'));
      r.servers.forEach(function (s) {
        var b = found.appendChild(button('tryb', '', function () {
          ['host', 'port', 'panel_port'].forEach(function (k) { f[k].value = s[k]; });
          (f.user.value ? f.password : f.user).focus();
        }));
        b.appendChild(el('b', '', s.name));
        b.appendChild(el('small', '', s.host + ', ' + tr('port SSH') + ' ' + s.port));
      });
    }, function (e) { say(info, e.message); }).then(function () { search.disabled = busy; });
  }

  function poll() {
    clearTimeout(timer);
    if (!opened) return;
    if (busy) return;  // send() woła poll() na końcu
    api('/tryb/stan').then(function (s) { if (!busy && opened) draw(s); }, function (e) { if (!busy) show('blad', e.message); })
      .then(function () { clearTimeout(timer); if (opened) timer = setTimeout(poll, going ? 300 : 1000); });
  }
  trust.hidden = form.hidden = true;

  return {
    // wait: strona czeka na połączenie i ma sama przejść do panelu
    open: function (wait) { opened = true; wanted = null; going = !!wait; poll(); },
    close: function () { opened = false; going = false; clearTimeout(timer); },
    // tryb jest już inny, niż pokazuje strona pod okienkiem, a połączenia jeszcze nie ma
    waiting: function () { return !!now && now.mode === 'interfejs' && !(now.tunnel && now.tunnel.state === 'polaczono'); }
  };
};
