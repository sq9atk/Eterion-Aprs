'use strict';
// Zakładka „Depesze”: lista rozmów, otwarta rozmowa i jej ścieżka. Program przysyła zmiany zdarzeniami (changed, message…).
window.Depesze = function (app) {
  var $ = Pomoc.$, el = Pomoc.el, spin = Pomoc.spin, api = Pomoc.api, twice = Pomoc.twice, cross = Pomoc.cross, failed = Pomoc.failed, paint = Pomoc.paint;
  var ago = app.ago, clock = app.clock, wysylka = window.Wysylka();
  var chats = Object.create(null), chatPeer = null, chatRows = [];
  var STATE = { czeka: Jezyk.t('czeka na nadanie'), przekazano: Jezyk.t('w Direwolfie'), nadano: Jezyk.t('nadano, czeka na potwierdzenie'), potwierdzono: Jezyk.t('potwierdzono'), odrzucono: Jezyk.t('odrzucono'), brak: Jezyk.t('brak odpowiedzi'), anulowano: Jezyk.t('anulowano'), bez_odpowiedzi: Jezyk.t('nadano w całości, bez czekania na odpowiedź'),
    wyslano: Jezyk.t('nadano do siebie'), wrocilo: Jezyk.t('wróciła z eteru'), bez_nadawania: Jezyk.t('do siebie, bez nadawania'),
    zapowiedz: Jezyk.t('czekam na odpowiedź rozmówcy'), wysylanie: Jezyk.t('wysyłam'), odbieranie: Jezyk.t('odbieram'), odebrano: Jezyk.t('odebrano'), niepelny: Jezyk.t('niepełny') };

  function goingText(s) {
    if (s.state === 'wysylanie') return s.left ? Jezyk.t('obrazek, zostało części: {0} z {1}').replace('{0}', s.left).replace('{1}', s.count) : Jezyk.t('obrazek, czeka na potwierdzenie');
    if (s.state === 'zapowiedz') return Jezyk.t('obrazek (części: {0}), czeka na odpowiedź').replace('{0}', s.count);
    return Jezyk.t('depesza, czeka na potwierdzenie') + (s.tries ? Jezyk.t(', próba {0} z 5').replace('{0}', s.tries) : '');
  }
  function drawChats() {
    var list = Object.keys(chats).map(function (k) { return chats[k]; }), unread = 0, box = document.createDocumentFragment();
    var going = [];
    list.sort(function (a, b) { return (b.last ? b.last.ts : 0) - (a.last ? a.last.ts : 0); });
    list.forEach(function (c) {
      unread += c.unread;
      (c.sending || []).forEach(function (s) { going.push(c.peer + ': ' + goingText(s)); });
      var li = el('li'), b = el('button');
      b.dataset.name = c.peer;
      var cells = b.appendChild(el('span', 'cells'));
      cells.appendChild(el('span', 'name', c.peer));
      cells.appendChild(el('small', '', c.last ? ago(c.last.ts) : ''));
      cells.appendChild(el('small', 'note', c.last ? (c.last.dir === 'out' ? Jezyk.t('Ty:') + ' ' : '') + c.last.text : Jezyk.t('pusta rozmowa')));
      if (c.unread) cells.appendChild(el('b', 'badge', c.unread));
      li.appendChild(b);
      li.appendChild(cross('rozmowa ' + c.peer, Jezyk.t('Usuń rozmowę z {0}').replace('{0}', c.peer), function (x) {
        api('/api/chat', { action: 'delete', peer: c.peer }).catch(failed(x));
      }));
      box.appendChild(li);
    });
    $('chats').textContent = '';
    $('chats').appendChild(box);
    $('chats-empty').hidden = list.length > 0;
    $('chats-clear').parentNode.hidden = !list.length;
    $('sending').hidden = !going.length;
    var tab = $('sending').parentNode;
    tab.title = going.length ? Jezyk.t('Wysyłam:') + '\n' + going.join('\n') : Jezyk.t('Rozmowy z innymi stacjami');
    $('unread').hidden = !unread;
    $('unread').textContent = unread;
    document.title = (unread ? '(' + unread + ') ' : '') + (app.config() && app.config().call ? app.config().call + ' ' : '') + 'Eterion APRS' + (app.version() ? ' ' + app.version() : '');
    if (chatPeer) drawPath();
  }
  function drawPath() {
    var own = chats[chatPeer] ? chats[chatPeer].path : null;
    var chosen = waysOf(chatPeer);
    $('chat-path').textContent = Jezyk.t('Ścieżka:') + ' ' + ((own === null ? app.config().path : own) || Jezyk.t('bez digi')) + ' ' + (own === null ? Jezyk.t('(domyślna)') : Jezyk.t('(własna)')) +
      ' · ' + (chosen === null ? Jezyk.t('eter i net') : chosen === 'radio' ? Jezyk.t('tylko eter') : Jezyk.t('tylko net'));
  }
  // „eter” / „net” rozmowy: program pamięta jedną drogę albo null, czyli obie
  function waysOf(peer) { return chats[peer] && chats[peer].ways || null; }
  function showWays(form, chosen) {
    form.radio.checked = chosen !== 'aprsis';
    form.aprsis.checked = chosen !== 'radio';
  }
  function checkedWays(form) { return ['radio', 'aprsis'].filter(function (way) { return form[way].checked; }); }
  // znak rozmówcy prowadzi do szczegółów jego stacji; „Powrót” wraca do rozmowy
  function stationLink(peer) {
    var a = el('a', 'do-stacji', peer);
    a.href = '#';
    a.title = Jezyk.t('Szczegóły stacji {0}').replace('{0}', peer);
    a.onclick = function (e) { e.preventDefault(); app.select(peer); };
    return a;
  }
  function openChat(peer, quietly) {
    chatPeer = peer;
    chatRows = [];
    pictures = {};
    $('chat-peer').textContent = '';
    $('chat-peer').appendChild(stationLink(peer));
    $('chat-options').open = false;
    drawMessages();
    drawPath();
    var own = chats[peer] ? chats[peer].path : null, form = $('chat-path-form').elements;
    form.own.checked = own !== null;
    form.path.value = own === null ? app.config().path : own;
    showWays(form, waysOf(peer));
    chatPaths.close();
    app.openTab('chat');
    $('messages').appendChild(spin(Jezyk.t('Wczytuję rozmowę')));
    loadChat();
    if (!quietly) $('chat-send').elements.text.focus();
  }
  function loadChat() {
    var peer = chatPeer;
    api('/api/chat/' + encodeURIComponent(peer)).then(function (data) {
      if (peer !== chatPeer) return;
      chatRows = data.messages;
      drawMessages();
      markRead();
    }, function (e) { drawMessages(); chatError(e.message); });
  }
  function markRead() {
    if (app.tab() === 'chat' && !document.hidden && chats[chatPeer] && chats[chatPeer].unread) api('/api/chat', { action: 'read', peer: chatPeer });
  }
  var pictures = {};  // gotowe obrazki otwartej rozmowy, żeby nie malować ich przy każdej zmianie listy
  function picture(m) {
    if (!pictures[m.id]) {
      var canvas = pictures[m.id] = el('canvas');
      paintPicture(canvas, m.image);
      canvas.setAttribute('role', 'img');
      canvas.setAttribute('aria-label', m.text);
    }
    var box = el('div', 'obrazek'), b = el('button', 'pobierz');
    box.appendChild(pictures[m.id]);
    b.type = 'button';
    b.title = Jezyk.t('Pobierz obrazek');
    b.setAttribute('aria-label', b.title);
    b.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-pobierz"/></svg>';
    b.onclick = function () { download(m); };
    box.appendChild(b);
    return box;
  }
  function paintPicture(canvas, image, most) {
    var bytes = atob(image.bits), levels = image.levels || 2;
    paint(canvas, image.w, image.h, function (i) {
      return levels > 2 ? bytes.charCodeAt(i) : bytes.charCodeAt(i >> 3) >> (7 - (i & 7)) & 1;
    }, levels, most);
  }
  // PNG 4×4 punkty na punkt obrazka. Przeglądarka pobiera go sama, a własne okno prosi o zapis program na tym komputerze
  function download(m) {
    var image = m.image, who = m.dir === 'out' ? app.config().call : m.peer;
    if (window.aprsOkno) {
      api('/tryb/obrazek', { w: image.w, h: image.h, levels: image.levels || 2, bits: image.bits, peer: who, ts: m.ts }).then(function (r) {
        chatError();
        $('chat-count').textContent = Jezyk.t('Zapisano:') + ' ' + r.path;
      }, function (e) { chatError(e.message); });
      return;
    }
    var canvas = el('canvas'), at = new Date(m.ts * 1000), link = el('a');
    function two(n) { return ('0' + n).slice(-2); }
    paintPicture(canvas, image, 4 * Math.max(image.w, image.h));
    link.download = [at.getFullYear(), two(at.getMonth() + 1), two(at.getDate())].join('-') + '_' + [two(at.getHours()), two(at.getMinutes()), two(at.getSeconds())].join('-') + '_' + who + '.png';
    link.href = canvas.toDataURL('image/png');
    document.body.appendChild(link);  // Firefox klika tylko to, co jest na stronie
    link.click();
    document.body.removeChild(link);
  }
  function about(image) {
    var line = el('small', '', image.w + '×' + image.h + ' · ' + Jezyk.t('{0} odc.').replace('{0}', image.levels) + ' · ');
    // strzałki ściskające kreskę: po jednej kompresja zwykła, po dwie mocniejsza
    var strong = image.codec === '4', mark = line.appendChild(el('span', 'kompresja', strong ? '»|«' : '›|‹'));
    mark.title = strong ? Jezyk.t('kompresja mocniejsza') : Jezyk.t('kompresja zwykła');
    mark.setAttribute('role', 'img');
    mark.setAttribute('aria-label', mark.title);
    line.appendChild(document.createTextNode(' · '));
    var frames = line.appendChild(el('span', '', Jezyk.t('ramki:') + ' ' + image.count));
    frames.title = image.count + ' × ' + [78, 217, 256, 512, 1024][image.long] + ' B';
    return line;
  }
  // pasek: ile części obrazka już poszło albo przyszło; liczby są w dymku
  function bar(image) {
    var box = el('span', 'postep'), done = image.count - image.left;
    box.title = Jezyk.t('zostało części: {0} z {1}').replace('{0}', image.left).replace('{1}', image.count);
    box.setAttribute('role', 'progressbar');
    box.setAttribute('aria-label', box.title);
    box.setAttribute('aria-valuemax', image.count);
    box.setAttribute('aria-valuenow', done);
    box.appendChild(el('i')).style.width = 100 * done / image.count + '%';
    return box;
  }
  // Ptaszki: pierwszy to wysłanie (przy obrazku od rozmówcy odebranie), drugi potwierdzenie; biały czeka, błękitny gotowe
  function ticks(into, m) {
    if (/^(anulowano|bez_nadawania)$/.test(m.state)) return;
    var going = /^(czeka|przekazano|zapowiedz|wysylanie|odbieranie|niepelny)$/.test(m.state);
    // ponawiana depesza już raz poszła, a obrazek jest wysłany, gdy nie została żadna część
    var sent = m.image ? m.state !== 'zapowiedz' && !m.image.left : !going || m.state === 'przekazano' && m.tries > 1;
    if (!sent && !going) return;
    var marks = [sent];
    if (sent && !/^(wyslano|wrocilo|bez_odpowiedzi)$/.test(m.state)) marks.push(/^(potwierdzono|odebrano)$/.test(m.state));  // tamte na potwierdzenie nie czekają, a odebrany obrazek program potwierdza sam
    var box = into.appendChild(el('span', 'ptaszki'));
    box.setAttribute('aria-hidden', 'true');  // to samo mówi napis obok
    marks.forEach(function (done) {
      box.appendChild(el('span', done ? 'gotowe' : '')).innerHTML = '<svg viewBox="0 0 16 12"><path class="obrys" d="M2 6.5l4 4L14 2"/><path d="M2 6.5l4 4L14 2"/></svg>';
    });
  }
  // --- okienko ramek: depeszy, obrazka albo dodatkowego beacona ---

  var shown = null, came = false;  // adres ramek, które są w okienku
  function packetsButton(id, received) {
    var b = el('button', 'pakiety');
    b.type = 'button';
    b.title = Jezyk.t('Pakiety');
    b.setAttribute('aria-label', b.title);
    b.innerHTML = '<svg class="ico" aria-hidden="true"><use xlink:href="#i-z-frames"/></svg>';
    b.onclick = function () { showPackets('/api/packets/' + id, received); };
    return b;
  }
  function showPackets(url, received) {
    shown = url;
    came = received;
    $('packets').textContent = '';
    $('packets').appendChild(spin(Jezyk.t('Wczytuję')));
    $('packets-dialog').hidden = false;
    $('packets-close').focus();
    loadPackets();
  }
  function loadPackets() {
    var url = shown, list = $('packets');
    api(url).then(function (data) {
      if (url !== shown) return;
      list.textContent = '';
      if (!data.packets.length) list.appendChild(el('li', '', url.indexOf('/api/beacon-frames/') === 0 ? Jezyk.t('Ten beacon jeszcze nic nie nadał.') : Jezyk.t('Tych ramek nie ma już w dzienniku.')));
      data.packets.forEach(function (p) {
        var li = list.appendChild(el('li', p.sent ? 'nadany' : ''));
        li.appendChild(el('code', '', p.raw));
        li.appendChild(el('small', '', p.sent ? (came ? Jezyk.t('odebrano') : Jezyk.t('nadano')) + ' ' + clock(p.sent) : Jezyk.t('nie nadano')));
      });
    }, function (e) { if (url === shown) { list.textContent = ''; list.appendChild(el('li', '', e.message)); } });
  }
  function closePackets() { shown = null; $('packets-dialog').hidden = true; }
  $('packets-close').onclick = closePackets;
  Pomoc.onEscape(4, function () { return shown !== null; }, closePackets);

  // ikonki „eter” i „net” zamiast napisu z drogą; cała droga jest w dymku
  function ways(into, route, dir) {
    var used = route.split(', ').map(function (r) { return dir === 'out' ? r.split('→')[0] : r.split('→').pop(); }).join('+').split('+');
    [['eter', 'radio', 'radio'], ['net', 'aprsis', 'net']].forEach(function (way) {
      if (used.indexOf(way[0] === 'eter' ? Jezyk.t('eter') : Jezyk.t('net')) < 0 && used.indexOf(way[0]) < 0) return;
      var mark = into.appendChild(el('span', 'droga ' + way[2]));
      mark.title = route;
      mark.setAttribute('aria-label', route);
      mark.innerHTML = '<svg aria-hidden="true"><use xlink:href="#i-' + way[1] + '"/></svg>';
    });
  }

  function drawMessages() {
    var box = $('messages'), bottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    box.textContent = '';
    chatRows.forEach(function (m) {
      var li = el('li', m.dir), state = '';
      // z lewej godzina i droga, z prawej pakiety i znak nadawcy: mój albo rozmówcy
      var who = li.appendChild(el('div', 'kto')), name = who.appendChild(el('b', '', m.dir === 'out' ? app.config().call : ''));
      if (m.dir !== 'out') name.appendChild(stationLink(chatPeer));
      var remove = el('button', 'usun', '✕');
      remove.type = 'button';
      remove.title = Jezyk.t('Usuń wiadomość');
      remove.setAttribute('aria-label', remove.title);
      twice(remove, Jezyk.t('Usunąć?'), function () { api('/api/chat', { action: 'remove', id: m.id }).catch(function (e) { chatError(e.message); }); });
      var drawn = m.image && m.image.bits;
      if (!drawn) li.appendChild(el('div', '', m.text));  // przy obrazku mówi on sam, a opis jest pod nim
      if (m.image && m.image.bits) li.appendChild(picture(m));
      if (m.image) li.appendChild(about(m.image));
      if (m.dir === 'out' || m.image) {
        state = STATE[m.state] + (!m.image && m.tries && !/^(potwierdzono|wyslano)$/.test(m.state) ? Jezyk.t(', próba {0} z 5').replace('{0}', m.tries) : '');
        if (m.image && m.state === 'wysylanie' && !m.image.left) state += Jezyk.t(', czekam na potwierdzenie');
        li.classList.add(m.state);
      }
      // rozmówca odbiera zapowiedź i prosi trzeci raz o części: długie ramki giną, a której digi to wina, nie słychać
      if (m.image && m.dir === 'out' && m.image.long && m.state !== 'potwierdzono' && m.image.rounds > 2) {
        li.appendChild(el('small', '', Jezyk.t('Części nie dochodzą. Skróć ramki i wyślij obrazek jeszcze raz.')));
      }
      var small = el('small', 'stan');
      small.appendChild(document.createTextNode(state + ' '));
      if (m.image && m.image.left && /^(wysylanie|odbieranie|niepelny)$/.test(m.state)) {
        if (m.state !== 'niepelny') small.appendChild(el('i', 'spin'));
        small.appendChild(bar(m.image));
      }
      // droga: swoje mówią tylko, którędy je nadaliśmy; u odebranych bez zapisanej drogi znamy tylko nasz koniec
      var route = m.route ? m.route.split(',').join(', ') : '';
      if (m.dir === 'out') route = route && route.split(', ').map(function (r) { return r + '→?'; }).join(', ');
      else if (!route && !m.image && m.source !== 'wlasne') route = '?→' + (m.source === 'aprsis' ? Jezyk.t('net') : Jezyk.t('eter'));
      var left = who.appendChild(el('span', 'lewa'));
      left.appendChild(el('span', 'godzina', clock(m.ts).slice(0, 5)));
      ways(left, route, m.dir);
      who.appendChild(packetsButton(m.id, m.dir === 'in'));
      who.appendChild(name);
      who.appendChild(remove);  // ✕ w samym rogu chmurki, reszta przed nim
      var action = { czeka: 'cancel', przekazano: 'cancel', nadano: 'cancel', brak: 'retry', anulowano: 'retry', odrzucono: 'retry' }[m.dir === 'out' ? m.state : ''] ||
        { zapowiedz: 'cancel', wysylanie: 'cancel', odbieranie: 'cancel', niepelny: 'retry' }[m.state];
      if (action === 'cancel') {
        // nadana depesza jeszcze się ponawia: dymek mówi, co krzyżyk przerywa
        small.appendChild(cross('przerwij ' + m.id, Jezyk.t(m.state === 'nadano' || m.state === 'przekazano' ? 'Przerwij ponawianie' : 'Przerwij'), function () {
          api('/api/chat', { action: 'cancel', id: m.id });
        }, Jezyk.t('Przerwać?')));
      } else if (action) {
        var b = el('button', '', m.dir === 'in' ? Jezyk.t('Poproś o resztę') : Jezyk.t('Wyślij ponownie'));
        b.onclick = function () { api('/api/chat', { action: action, id: m.id }); };
        small.appendChild(b);
      }
      if (m.image && m.dir === 'out' && /^(zapowiedz|brak|bez_odpowiedzi)$/.test(m.state)) {
        var push = el('button', '', m.state === 'bez_odpowiedzi' ? Jezyk.t('Nadaj jeszcze raz') : Jezyk.t('Nie czekaj'));
        push.title = Jezyk.t('Nadaj zapowiedź i od razu wszystkie części, bez czekania na odpowiedź. Dla rozmówcy, który tylko odbiera.');
        push.onclick = function () { api('/api/chat', { action: 'push', id: m.id }); };
        small.appendChild(push);
      }
      if (state) ticks(small, m);  // przy samej prawej krawędzi
      if (state || small.children.length) li.appendChild(small);
      box.appendChild(li);
    });
    if (bottom) box.scrollTop = box.scrollHeight;
  }
  function chatError(text) { $('chat-count').className = text ? 'bad' : ''; $('chat-count').textContent = text || ''; }
  // --- okienko nowej rozmowy ---

  var dialog = $('chat-dialog'), starting = dialog.firstElementChild, fields = starting.elements, status = starting.querySelector('[role=status]');
  var edited = {};  // pola ruszone ręką: wpisywanie znaku już ich nie zmienia
  function typed() { return fields.to.value.trim().toUpperCase(); }
  function ownPath(peer) { return chats[peer] ? chats[peer].path : null; }
  // znana rozmowa podpowiada swoją ścieżkę i drogi, nowa domyślne
  function suggest() {
    var peer = typed(), own = ownPath(peer);
    if (!edited.path) fields.path.value = own === null ? app.config().path : own;
    if (!edited.ways) showWays(fields, waysOf(peer));
  }
  function closeDialog() { dialog.hidden = true; newPaths.close(); }
  $('chat-new').firstElementChild.onclick = function () {
    starting.reset();
    edited = {};
    status.textContent = '';
    suggest();
    dialog.hidden = false;
    fields.to.focus();
  };
  $('chat-dialog-close').onclick = closeDialog;
  Pomoc.onEscape(4, function () { return !dialog.hidden; }, closeDialog);
  fields.to.oninput = suggest;
  fields.path.oninput = function () { edited.path = true; };
  fields.radio.onchange = fields.aprsis.onchange = function () { edited.ways = true; };
  starting.onsubmit = function (e) {
    e.preventDefault();
    var peer = typed(), path = fields.path.value.trim().toUpperCase(), ways = checkedWays(fields);
    if (!peer) { fields.to.focus(); return; }
    var own = path === app.config().path ? null : path, chosen = ways.length === 1 ? ways[0] : null;
    function start() { closeDialog(); openChat(peer); }
    // nic własnego do zapisania: rozmowa powstanie z pierwszą depeszą
    if (ways.length && own === ownPath(peer) && chosen === waysOf(peer)) return start();
    api('/api/chat', { action: 'path', peer: peer, path: own, ways: ways }).then(function () {
      var chat = chats[peer] || (chats[peer] = { peer: peer, unread: 0, last: null });
      chat.path = own;
      chat.ways = chosen;
      start();
    }, function (e) { status.textContent = e.message; });
  };
  $('chats').onclick = function (e) { var b = e.target.closest('button'); if (b) openChat(b.dataset.name); };
  $('chat-back').onclick = function () { chatPeer = null; app.openTab('chats'); };
  $('chat-path-form').onsubmit = function (e) {
    e.preventDefault();
    api('/api/chat', { action: 'path', peer: chatPeer, path: this.elements.own.checked ? this.elements.path.value : null, ways: checkedWays(this.elements) })
      .then(function () { $('chat-options').open = false; chatError(); }, function (e) { chatError(e.message); });
  };
  $('chat-path-form').elements.path.oninput = function () { $('chat-path-form').elements.own.checked = true; };
  var deleteArmed = 0;
  $('chat-delete').onclick = function () {
    var b = this;
    if (Date.now() - deleteArmed < 4000) {
      deleteArmed = 0;
      b.textContent = Jezyk.t('Usuń rozmowę');
      api('/api/chat', { action: 'delete', peer: chatPeer }).then(function () { chatPeer = null; app.openTab('chats'); });
      return;
    }
    deleteArmed = Date.now();
    b.textContent = Jezyk.t('Kliknij jeszcze raz, żeby usunąć');
    setTimeout(function () { b.textContent = Jezyk.t('Usuń rozmowę'); }, 4000);
  };
  var text = $('chat-send').elements.text;
  text.oninput = function () {
    var n = text.value.trim().length;
    chatError();
    $('chat-count').textContent = n > 67 ? Jezyk.t('znaków: {0}, depesz co najmniej: {1}').replace('{0}', n).replace('{1}', Math.ceil(n / 67)) : n ? Jezyk.t('{0} z 67').replace('{0}', n) : '';
  };
  text.onkeydown = function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('chat-send').onsubmit(e); }
  };
  $('chat-send').onsubmit = function (e) {
    e.preventDefault();
    var value = text.value;
    if (!value.trim()) return;
    text.value = '';
    api('/api/message', { to: chatPeer, text: value }).then(function () { chatError(); }, function (e) { text.value = value; chatError(e.message); });
  };
  document.addEventListener('visibilitychange', markRead);
  $('chat-image').onclick = function () { wysylka.open(chatPeer); };
  wysylka.dropTarget($('messages').parentNode, function () { wysylka.open(chatPeer); });
  var newPaths = app.pathPicker(fields.path.parentNode, fields.path, function () { return typed() || null; });
  var chatPaths = app.pathPicker($('chat-path-form').elements.path, $('chat-path-form').elements.path, function () { return chatPeer; });
  twice($('chats-clear'), Jezyk.t('Usunąć wszystkie rozmowy?'), function (b) { api('/api/clear', { what: 'chats' }).catch(failed(b)); });
  twice($('chat-clear'), Jezyk.t('Usunąć depesze?'), function () {
    api('/api/chat', { action: 'clear', peer: chatPeer }).catch(function (e) { chatError(e.message); });
  });

  // --- „Wyślij Eterionem” z menedżera plików: obrazek czeka w programie na tym komputerze, tu wybór rozmowy ---

  var sending = $('send-dialog'), sendForm = sending.firstElementChild, waitingFile = null;
  function closeSend() {
    sending.hidden = true;
    waitingFile = null;
    URL.revokeObjectURL($('send-picture').src);
    $('send-picture').removeAttribute('src');
  }
  function sendTo(peer) {
    var file = waitingFile;
    closeSend();
    openChat(peer, true);
    wysylka.openWith(peer, file);
  }
  function askWhom(file) {
    waitingFile = file;
    sendForm.reset();
    $('send-picture').src = URL.createObjectURL(file);
    var box = $('send-chats');
    box.textContent = '';
    Object.keys(chats).sort(function (a, b) { return (chats[b].last ? chats[b].last.ts : 0) - (chats[a].last ? chats[a].last.ts : 0); }).forEach(function (peer) {
      var b = box.appendChild(el('button', '', peer));
      b.type = 'button';
      b.onclick = function () { sendTo(peer); };
    });
    sending.hidden = false;
    (box.firstChild || sendForm.elements.to).focus();
  }
  function takeFile() {
    if (document.documentElement.classList.contains('z-telefonu')) return;  // plik czeka na komputerze, nie w telefonie
    fetch('/tryb/do-wyslania', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) return;
      var name = decodeURIComponent(r.headers.get('X-Nazwa') || 'obrazek');
      return r.blob().then(function (blob) {
        var file = blob;
        try { file = new File([blob], name, { type: blob.type }); } catch (e) { file.name = name; }  // stary WebKit
        askWhom(file);
      });
    }).catch(function () { /* program zamknięty */ });
  }
  sendForm.onsubmit = function (e) {
    e.preventDefault();
    var peer = sendForm.elements.to.value.trim().toUpperCase();
    if (peer) sendTo(peer); else sendForm.elements.to.focus();
  };
  $('send-close').onclick = closeSend;
  Pomoc.onEscape(4, function () { return !sending.hidden; }, closeSend);
  window.addEventListener('wyslij-plik', takeFile);  // od okna programu, gdy było już otwarte
  window.addEventListener('focus', takeFile);  // przeglądarka: strona, na którą wracasz

  // --- zdarzenia z programu ---

  function seed(list) {
    chats = Object.create(null);
    list.forEach(function (c) { chats[c.peer] = c; });
    if (chatPeer) loadChat();
  }
  function changed(c) {
    chats[c.peer] = c;
    drawChats();
    if (c.peer === chatPeer) markRead();
  }
  function gone(peer) {
    delete chats[peer];
    if (peer === chatPeer) { chatRows = []; drawMessages(); }
    drawChats();
  }
  function cleared(peer) {
    if (peer !== chatPeer) return;
    chatRows = [];
    pictures = {};
    drawMessages();
  }
  function removed(id) {
    chatRows = chatRows.filter(function (r) { return r.id !== id; });
    drawMessages();
  }
  function message(m) {
    if (m.peer !== chatPeer) return;
    var i = chatRows.findIndex(function (r) { return r.id === m.id; });
    if (i < 0) chatRows.push(m); else chatRows[i] = m;
    if (shown === '/api/packets/' + m.id) loadPackets();
    drawMessages();
  }

  return { takeFile: takeFile, open: openChat, packets: showPackets, shownPackets: function () { return shown && [shown, came]; }, draw: drawChats, peer: function () { return chatPeer; },
    seed: seed, changed: changed, gone: gone, cleared: cleared, removed: removed, message: message };
};
