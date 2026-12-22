/* Start Creative — Shared Navigation, Bilingual Toggle & Lightbox Helpers */
(function () {
  const yr = document.getElementById('yr');
  if (yr) yr.textContent = new Date().getFullYear();

  const menuBtn = document.getElementById('menu');
  const linksEl = document.getElementById('links');
  if (menuBtn && linksEl) {
    menuBtn.onclick = () => linksEl.classList.toggle('open');
    linksEl.querySelectorAll('a').forEach(a => a.addEventListener('click', () => linksEl.classList.remove('open')));
  }

  // Bilingual EN/FR toggle persisted in localStorage
  let currentLang = 'en';
  try {
    const saved = localStorage.getItem('sc_lang');
    if (saved === 'fr' || saved === 'en') currentLang = saved;
    else if ((navigator.language || '').toLowerCase().startsWith('fr')) currentLang = 'fr';
  } catch (e) {}

  function applyLang(l) {
    currentLang = l;
    document.documentElement.lang = l;
    try { localStorage.setItem('sc_lang', l); } catch (e) {}
    document.querySelectorAll('[data-en]').forEach(el => {
      if (el.dataset[l] !== undefined) el.innerHTML = el.dataset[l];
    });
    const langBtn = document.getElementById('lang');
    if (langBtn) langBtn.textContent = l === 'en' ? 'FR' : 'EN';
    window.dispatchEvent(new CustomEvent('sc:langchange', { detail: { lang: l } }));
  }

  const langBtn = document.getElementById('lang');
  if (langBtn) langBtn.onclick = () => applyLang(currentLang === 'en' ? 'fr' : 'en');
  if (currentLang === 'fr') applyLang('fr');

  window.SC = {
    getLang: () => currentLang,
    setLang: applyLang,
    esc: (s) => String(s || '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m])),
  };

  // Reveal on scroll
  const io = new IntersectionObserver(entries => {
    entries.forEach(x => {
      if (x.isIntersecting) {
        x.target.classList.add('in');
        io.unobserve(x.target);
      }
    });
  }, { threshold: 0.08 });
  document.querySelectorAll('.reveal').forEach(el => io.observe(el));
})();
