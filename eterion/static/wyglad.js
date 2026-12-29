'use strict';
// Wygląd strony: klasy motywu na <html> i kolor pod mapą. Wczytywany w <head>, przed treścią, żeby strona
// od pierwszej chwili miała ostatni wygląd, a nie jasny aż do nadejścia ustawień z programu.
// Klasy motywu zależą tylko od motywu, a „mapa-…” i „kolor-…” (z mapa.js, setBase) tylko od mapy.
window.Wyglad = (function () {
  var root = document.documentElement;
  var THEMES = { jasny: 'jasny plaski', ciemny: 'aprsdroid ciemny plaski', aprsdroid: 'aprsdroid droid plaski', wojskowy: 'wojsko', morski: 'morski plaski', kremowy: 'kremowy plaski', 'eterion-ciemny': 'eterion-ciemny plaski', 'eterion-jasny': 'eterion-jasny plaski' };
  var ALL = ['jasny', 'aprsdroid', 'ciemny', 'droid', 'wojsko', 'morski', 'kremowy', 'eterion-ciemny', 'eterion-jasny', 'plaski', 'mapa-ciemna',
    'kolor-jasna', 'kolor-ciemna', 'kolor-wojskowa', 'kolor-morska', 'kolor-kremowa', 'kolor-eterion-ciemna', 'kolor-eterion-jasna'];
  function read(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function paint(classes, land) {
    ALL.forEach(function (name) {
      var on = classes.indexOf(name) >= 0;
      if (root.classList.contains(name) !== on) root.classList.toggle(name, on);
    });
    if (land) root.style.setProperty('--mapa-tlo', land);
  }
  // Ciemny i APRSdroid to te same okna jak w telefonie
  function classesOf(theme) { return (THEMES[theme] || '').split(' '); }

  var saved = read('wyglad-klasy');
  // pierwsze otwarcie: domyślny wygląd z config.py (Morski i ciemna mapa), zanim przyjdą ustawienia
  paint(saved === null ? classesOf(read('wyglad') || 'morski').concat('mapa-ciemna', 'kolor-ciemna') : saved.split(' '), read('wyglad-tlo') || '#232a2e');

  return {
    // map: klasy mapy, land: kolor lądu, widoczny, zanim mapa się narysuje
    set: function (theme, map, land) {
      var classes = classesOf(theme).concat(map);
      paint(classes, land);
      localStorage.setItem('wyglad', theme);  // dla strony „Tryb pracy”
      localStorage.setItem('wyglad-klasy', classes.join(' '));
      localStorage.setItem('wyglad-tlo', land);
    }
  };
}());
