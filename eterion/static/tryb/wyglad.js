// Wygląd panelu na stronie trybu pracy. Panel zapisuje go w przeglądarce, więc strona od razu ma dobre kolory.
window.wyglad = function (theme) {
  var saved = null;
  try { saved = localStorage.getItem('wyglad'); } catch (e) { /* zablokowana pamięć strony */ }
  theme = saved || theme;
  document.documentElement.className = theme === 'wojskowy' ? 'wojsko' : theme === 'sredni' ? 'sredni' : theme === 'morski' || theme === 'lcd' || theme === 'gg' ? theme : theme === 'ciemny' || theme === 'aprsdroid' ? 'aprsdroid' : '';
};
window.wyglad();
