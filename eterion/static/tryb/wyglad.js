// Wygląd panelu na stronie trybu pracy. Panel zapisuje go w przeglądarce, więc strona od razu ma dobre kolory.
window.wyglad = function (theme) {
  var saved = null;
  try { saved = localStorage.getItem('wyglad'); } catch (e) { /* zablokowana pamięć strony */ }
  theme = saved || theme;
  document.documentElement.className = theme === 'aprsdroid' ? 'aprsdroid droid' : theme === 'las' ? 'moro las' : theme === 'lab' ? 'lab' : theme === 'wojskowy' ? 'wojsko' : theme === 'morski' || theme === 'lcd' || theme === 'moro' ? theme : theme === 'ciemny' || theme === 'aprsdroid' ? 'aprsdroid' : '';
};
window.wyglad();
