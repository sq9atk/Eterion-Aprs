'use strict';
// Zakładki mapy: zapamiętane miejsce i przybliżenie. Najczęściej używane są na górze, najwyżej 10,
// przy jedenastej wypada ta najdłużej nieużywana. Trzymane w przeglądarce i w widok.json (tryb/widok.js).
// Okienko („panel”) wkłada na mapę mapa.js, bo przy zmianie jej rodzaju przenosi je na nową.
window.Zakladki = function (map, button, locator) {
  var el = Pomoc.el, MAX = 10;
  var panel = el('div', 'bookmarks'), veil = el('div', 'veil'), editing = null, made = 0;
  panel.hidden = veil.hidden = true;
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', Jezyk.t('Zakładki mapy'));
  // kliknięcia, kółko i strzałki w okienku i na przygaszonym tle nie mogą ruszać mapy pod spodem
  [veil, panel].forEach(function (part) {
    L.DomEvent.disableClickPropagation(part);
    L.DomEvent.disableScrollPropagation(part);
    ['mousedown', 'click', 'dblclick', 'wheel', 'touchstart', 'touchmove', 'touchend'].forEach(function (type) {
      part.addEventListener(type, function (e) { e.stopPropagation(); });
    });
  });
  panel.addEventListener('keydown', function (e) { if (e.key !== 'Escape' && e.key !== 'Esc') e.stopPropagation(); });
  Pomoc.onEscape(2, function () { return !panel.hidden; }, function () {
    if (editing !== null) { editing = null; draw(); } else close();
  });

  function load() {
    var list;
    try { list = JSON.parse(localStorage.getItem('zakladki')); } catch (e) { /* zepsuty zapis: pusta lista */ }
    return (Array.isArray(list) ? list : []).filter(function (b) {
      return b && typeof b.n === 'string' && isFinite(b.lat) && isFinite(b.lon) && isFinite(b.z);
    });
  }
  function save(list) { localStorage.setItem('zakladki', JSON.stringify(list)); }
  function order(a, b) { return b.c - a.c || b.t - a.t; }
  function change(id, action) {
    var list = load();
    list.forEach(function (b, i) { if (b.id === id) action(list, i); });
    save(list);
    draw();
  }

  function add(name) {
    var at = map.getCenter(), list = load();
    while (list.length >= MAX) {
      var oldest = 0;
      list.forEach(function (b, i) { if (b.t < list[oldest].t) oldest = i; });
      list.splice(oldest, 1);
    }
    list.push({ id: Date.now() + '-' + (++made), n: name || locator(at.lat, at.lng, 2), lat: +at.lat.toFixed(5), lon: +at.lng.toFixed(5), z: map.getZoom(), c: 0, t: Date.now() });
    save(list);
  }
  function go(mark) {
    // okienko zostaje otwarte, a nowa kolejność czeka do następnego rysowania, żeby wiersze nie skakały pod kursorem
    var list = load();
    list.forEach(function (b) { if (b.id === mark.id) { b.c++; b.t = Date.now(); } });
    save(list);
    map.setView([mark.lat, mark.lon], mark.z);
  }

  function input(value, label) {
    var field = el('input');
    field.value = value;
    field.maxLength = 30;
    field.autocomplete = 'off';
    field.placeholder = label;
    field.setAttribute('aria-label', label);
    return field;
  }
  function textButton(text, title, type) {
    var b = el('button', '', text);
    b.type = type || 'button';
    if (title) { b.title = title; b.setAttribute('aria-label', title); }
    return b;
  }

  function row(mark) {
    var li = el('li');
    if (editing === mark.id) {
      var form = el('form'), field = input(mark.n, Jezyk.t('Nazwa zakładki'));
      form.appendChild(field);
      form.appendChild(textButton('OK', Jezyk.t('Zapisz nazwę'), 'submit'));
      form.onsubmit = function (e) {
        e.preventDefault();
        editing = null;
        change(mark.id, function (list, i) { list[i].n = field.value.trim() || list[i].n; });
      };
      li.appendChild(form);
      setTimeout(function () { field.focus(); field.select(); }, 0);
      return li;
    }
    var name = textButton(mark.n);
    name.className = 'name';
    name.title = Jezyk.t('Pokaż na mapie');
    name.onclick = function () { go(mark); };
    var rename = textButton('✎', Jezyk.t('Zmień nazwę'));
    rename.onclick = function () { editing = mark.id; draw(); };
    li.appendChild(name);
    li.appendChild(rename);
    var remove = textButton('✕', Jezyk.t('Usuń zakładkę'));
    remove.onclick = function () { change(mark.id, function (list, i) { list.splice(i, 1); }); };
    li.appendChild(remove);
    return li;
  }

  var list = el('ul'), empty = el('p', 'hint', Jezyk.t('Ustaw mapę, wpisz nazwę i zapisz.'));
  var newForm = el('form'), newName = input('', Jezyk.t('Nazwa zakładki'));
  var head = el('div', 'head'), x = Pomoc.shutButton(close);
  head.appendChild(el('b', '', Jezyk.t('Zakładki mapy')));
  head.appendChild(x);
  newForm.appendChild(newName);
  newForm.appendChild(textButton(Jezyk.t('Zapisz'), Jezyk.t('Zapisz ten widok'), 'submit'));
  [head, list, empty, newForm].forEach(function (part) { panel.appendChild(part); });
  newForm.onsubmit = function (e) {
    e.preventDefault();
    add(newName.value.trim());
    newName.value = '';
    editing = null;
    draw();
  };

  function draw() {
    var marks = load().sort(order);
    list.textContent = '';
    marks.forEach(function (mark) { list.appendChild(row(mark)); });
    empty.hidden = marks.length > 0;
  }
  function close() {
    panel.hidden = veil.hidden = true;
    editing = null;
    button.setAttribute('aria-expanded', false);
  }
  button.setAttribute('aria-expanded', false);
  Pomoc.onOutside(veil, close);

  return {
    veil: veil,
    panel: panel,
    toggle: function () {
      if (!panel.hidden) return close();
      draw();
      panel.hidden = veil.hidden = false;
      button.setAttribute('aria-expanded', true);
    }
  };
};
