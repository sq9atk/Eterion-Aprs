'use strict';
// Dymki podpowiedzi zamiast systemowych „title”. Własne, bez jQuery: jeden element dla całej strony,
// teksty tylko przez textContent. Na czas pokazywania „title” jest pusty, żeby nie wyszły dwa dymki naraz.
(function () {
  var DELAY = 350, GAP = 8;
  var box = null, node = null, text = '', timer = null, watch = null;

  function enabled() { return localStorage.getItem('dymki') !== '0'; }

  // najbliższy przodek z podpowiedzią; pusty title to też ten, który sami wygasiliśmy
  function owner(e) {
    while (e && e.getAttribute) {
      if (e === node || e.getAttribute('title')) return e;
      e = e.parentNode;
    }
    return null;
  }

  function take() {
    var t = node.getAttribute('title');
    if (!t) return false;
    text = t;
    node.setAttribute('title', '');
    return true;
  }

  function hide() {
    clearTimeout(timer);
    clearInterval(watch);
    if (box) box.style.display = 'none';
  }

  function leave() {
    hide();
    if (node && node.getAttribute('title') === '') node.setAttribute('title', text);
    node = null;
  }

  function place() {
    var r = node.getBoundingClientRect(), view = document.documentElement;
    box.style.left = box.style.top = '0';  // w rogu ma pełną szerokość do zmierzenia
    var w = box.offsetWidth, h = box.offsetHeight;
    var left = Math.max(4, Math.min(r.left + r.width / 2 - w / 2, view.clientWidth - w - 4));
    var above = r.bottom + GAP + h > view.clientHeight;
    box.style.left = Math.round(left) + 'px';
    box.style.top = Math.round(Math.max(4, above ? r.top - GAP - h : r.bottom + GAP)) + 'px';
    box.className = above ? 'above' : '';
    box.firstChild.style.left = Math.round(Math.max(8, Math.min(r.left + r.width / 2 - left, w - 8))) + 'px';
  }

  function show() {
    if (!box) {
      box = document.body.appendChild(document.createElement('div'));
      box.id = 'dymek';
      box.setAttribute('role', 'tooltip');
      box.appendChild(document.createElement('i'));
      box.appendChild(document.createElement('span'));
    }
    box.lastChild.textContent = text;
    box.style.display = 'block';
    place();
    // lista mogła się przerysować albo program zmienić napis pod kursorem
    watch = setInterval(function () {
      if (!document.body.contains(node)) return leave();
      if (take()) { box.lastChild.textContent = text; place(); }
    }, 500);
  }

  document.addEventListener('mouseover', function (e) {
    var next = owner(e.target);
    if (next === node) return;
    leave();
    if (!next || !enabled()) return;
    node = next;
    if (take()) timer = setTimeout(show, DELAY); else node = null;
  });
  document.addEventListener('mouseout', function (e) { if (!e.relatedTarget) leave(); });
  // po kliknięciu i przewinięciu dymek znika, ale title wraca dopiero po zjechaniu z elementu
  document.addEventListener('mousedown', hide, true);
  document.addEventListener('scroll', hide, true);
  document.addEventListener('wheel', hide, true);
  document.addEventListener('keydown', hide, true);

  var option = document.getElementById('dymki');
  if (option) {
    option.checked = enabled();
    option.onchange = function () {
      localStorage.setItem('dymki', option.checked ? '1' : '0');
      if (!option.checked) leave();
    };
  }
})();
