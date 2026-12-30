// Applies the saved theme and language before first paint so there is no flash.
// A file rather than an inline script, so the Content-Security-Policy in _headers can refuse inline scripts.
(function () {
  var theme, lang, accentCss;
  try {
    theme = localStorage.getItem('ilna-theme');
    lang = localStorage.getItem('ilna-lang');
    // the logged-in user's theme color, written by src/lib/accent.ts
    accentCss = localStorage.getItem('ilna-accent-css');
  } catch {
    // storage may be blocked; the defaults below are used
  }
  if (accentCss) {
    var style = document.createElement('style');
    style.id = 'ilna-accent';
    style.textContent = accentCss;
    document.head.appendChild(style);
  }
  if (theme !== 'dark' && theme !== 'light') {
    theme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  if (lang !== 'ar' && lang !== 'en') {
    lang = (navigator.language || '').toLowerCase().indexOf('ar') === 0 ? 'ar' : 'en';
  }
  var root = document.documentElement;
  root.setAttribute('data-theme', theme);
  // the phone browser bar matches the top bar
  var bar = document.querySelector('meta[name="theme-color"]');
  if (bar) bar.setAttribute('content', theme === 'dark' ? '#151514' : '#fffdf9');
  root.setAttribute('lang', lang);
  root.setAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
})();
