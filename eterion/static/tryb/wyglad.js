// Wygląd panelu na stronie trybu pracy. Panel zapisuje go w przeglądarce, więc strona od razu ma dobre kolory.
window.wyglad = function (theme) {
  var saved = null;
  try { saved = localStorage.getItem('wyglad'); } catch (e) { /* zablokowana pamięć strony */ }
  theme = saved || theme || 'morski';  // domyślny, zanim program poda swój
  // te same klasy co THEMES w ../wyglad.js; osobno, bo ta strona jest zawsze z tego komputera, a panel bywa z serwera
  document.documentElement.className = { jasny: 'jasny', ciemny: 'aprsdroid ciemny', aprsdroid: 'aprsdroid droid', wojskowy: 'wojsko', morski: 'morski', kremowy: 'kremowy', 'eterion-ciemny': 'eterion-ciemny', 'eterion-jasny': 'eterion-jasny' }[theme] || '';
};
window.wyglad();
