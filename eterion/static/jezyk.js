'use strict';
// Język interfejsu. Teksty w stronie są po polsku; angielskie bierze ze słownika window.JEZYK_EN (jezyk/en.js
// i części dokładane przez Jezyk.add; klucz: polski napis bez spacji na brzegach). Po zmianie języka stronę
// trzeba przeładować, żeby także teksty składane przez program powstały od razu w nowym.
window.Jezyk = (function () {
  var ATTRS = ['title', 'placeholder', 'aria-label'];
  var loaded = 'en';  // domyślny; z tym językiem strona się wczytała
  try { loaded = localStorage.getItem('jezyk') || 'en'; } catch (e) { /* bez pamięci przeglądarki zostaje angielski */ }
  var current = loaded;

  function add(dict) {
    var words = window.JEZYK_EN = window.JEZYK_EN || {};
    Object.keys(dict).forEach(function (key) { words[key] = dict[key]; });
  }
  function t(text) {
    var words = window.JEZYK_EN || {};
    return current === 'en' && Object.prototype.hasOwnProperty.call(words, text) ? words[text] : text;
  }
  // tłumaczy napis, zostawiając spacje na brzegach
  function turn(value) {
    var core = value.trim();
    return value.replace(core, function () { return t(core); });
  }
  function walk(node) {
    if (node.nodeType === 3) {
      var text = turn(node.nodeValue);
      if (text !== node.nodeValue) node.nodeValue = text;
      return;
    }
    if (node.nodeType !== 1) return;
    var tag = node.nodeName.toLowerCase();
    if (tag === 'script' || tag === 'style' || tag === 'svg') return;
    ATTRS.forEach(function (name) {
      var value = node.getAttribute(name);
      if (value !== null) node.setAttribute(name, turn(value));
    });
    if (tag === 'textarea') return;  // w środku jest to, co wpisał użytkownik
    for (var child = node.firstChild; child; child = child.nextSibling) walk(child);
  }
  function apply() {
    document.documentElement.lang = current;
    walk(document.body);
    document.title = turn(document.title);
  }
  // Zwraca true, gdy zapamiętany język jest inny niż ten, z którym strona się wczytała.
  function set(lang) {
    current = lang;
    try { localStorage.setItem('jezyk', lang); }
    catch (e) {
      apply();  // bez pamięci przeglądarki przeładowanie nic nie da: tłumaczy stronę na miejscu
      return false;
    }
    return lang !== loaded;
  }

  if (loaded === 'en') document.addEventListener('DOMContentLoaded', apply);

  return { add: add, set: set, t: t };
}());
