/* Start Creative: header, footer and language for the portfolio, the guides and the articles */
(function () {
  const root = document.documentElement;
  // Articles are written in English only, so their page never switches.
  const fixed = !document.querySelector('[data-fr]') || !!document.querySelector('article.page-hero');
  let lang = (navigator.language || '').toLowerCase().startsWith('fr') ? 'fr' : 'en';
  try { const v = localStorage.sclang; if (v === '1') lang = 'fr'; else if (v === '0') lang = 'en'; } catch (e) {} // same choice as the homepage
  if (fixed) lang = 'en';

  // Posts written by the publishing tool carry the old header and footer: replace them with the current ones.
  const old = document.querySelector('header:not(.top)');
  if (old) {
    old.className = 'top';
    old.innerHTML = '<a href="/" class="logo">Start Creative</a><nav><a href="/#photography">Photography</a><a href="/#film">Film</a><a href="/#production">Production</a><a href="/#work">Work</a></nav><a class="btn" href="/#book">Book a shoot</a>';
    const f = document.querySelector('footer');
    if (f) { f.className = 'end'; f.innerHTML = '<a href="/">Home</a><a href="/projects/">Full portfolio</a><a href="/blog/">Guides</a><a href="/booking/">Pick a time online</a><a href="mailto:info@startcreative.ca">info@startcreative.ca</a><span>© Start Creative</span>'; }
  }

  const button = document.getElementById('lang');
  function apply(l) {
    lang = l; root.lang = l;
    document.querySelectorAll('[data-en]').forEach(e => { e.textContent = e.dataset[l]; });
    if (button) { button.textContent = l === 'en' ? 'FR' : 'EN'; button.setAttribute('aria-label', l === 'en' ? 'Français' : 'English'); }
    window.dispatchEvent(new Event('sc:lang'));
  }
  if (button) button.onclick = () => { apply(lang === 'en' ? 'fr' : 'en'); try { localStorage.sclang = lang === 'fr' ? '1' : '0'; } catch (e) {} };
  window.SC = {
    t: (en, fr) => lang === 'fr' ? fr : en,
    esc: s => String(s ?? '').replace(/[&<>"']/g, m => '&#' + m.charCodeAt(0) + ';'),
  };
  if (!fixed) apply(lang);
})();
