'use strict';
// Wygląd strony: klasy motywu na <html> i kolor pod mapą. Wczytywany w <head>, przed treścią, żeby strona
// od pierwszej chwili miała ostatni wygląd, a nie jasny aż do nadejścia ustawień z programu.
// Klasy liczy mapa.js (setBase), bo część zależy od rodzaju mapy.
window.Wyglad = (function () {
  var root = document.documentElement;
  var THEMES = { ciemny: 'aprsdroid', aprsdroid: 'aprsdroid droid', wojskowy: 'wojsko', morski: 'morski', lcd: 'lcd', moro: 'moro', las: 'moro las', lab: 'lab' };
  var ALL = ['aprsdroid', 'droid', 'wojsko', 'morski', 'lcd', 'moro', 'las', 'lab',
    'mapa-ciemna', 'mapa-lcd', 'mapa-moro', 'mapa-lab', 'mapa-filtr', 'mapa-offline', 'mapa-noc'];
  function read(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function paint(classes, land) {
    ALL.forEach(function (name) {
      var on = classes.indexOf(name) >= 0;
      if (root.classList.contains(name) !== on) root.classList.toggle(name, on);
    });
    if (land) root.style.setProperty('--mapa-tlo', land);
  }
  // Ciemny i APRSdroid to te same okna jak w telefonie; różni je mapa
  function classesOf(theme) { return (THEMES[theme] || '').split(' '); }

  var saved = read('wyglad-klasy');
  paint(saved === null ? classesOf(read('wyglad')) : saved.split(' '), read('wyglad-tlo'));

  return {
    // map: klasy „mapa-…”, land: kolor lądu, widoczny, zanim mapa się narysuje
    set: function (theme, map, land) {
      var classes = classesOf(theme).concat(map);
      paint(classes, land);
      localStorage.setItem('wyglad', theme);  // dla strony „Tryb pracy”
      localStorage.setItem('wyglad-klasy', classes.join(' '));
      localStorage.setItem('wyglad-tlo', land);
    }
  };
}());
