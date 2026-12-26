// Wygląd panelu na stronie trybu pracy. Panel zapisuje go w przeglądarce, więc strona od razu ma dobre kolory.
window.wyglad = function (theme) {
  var saved = null;
  try { saved = localStorage.getItem('wyglad'); } catch (e) { /* zablokowana pamięć strony */ }
  theme = saved || theme;
  // te same klasy co THEMES w ../wyglad.js; osobno, bo ta strona jest zawsze z tego komputera, a panel bywa z serwera
  document.documentElement.className = { ciemny: 'aprsdroid ciemny', aprsdroid: 'aprsdroid droid', wojskowy: 'wojsko', morski: 'morski', lcd: 'lcd', lab: 'lab' }[theme] || '';
};
window.wyglad();
