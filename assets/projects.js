/* Start Creative: portfolio. Everything shown comes from /media/portfolio/portfolio.json */
(async function () {
  const { t, esc } = window.SC, $ = id => document.getElementById(id);
  // The catalogue writes brand names in capitals and joins phrases with dashes and dots; the page does not.
  const tidy = s => String(s ?? '').replace(/AFFFAIR/g, 'Afffair').replace(/TEMPER/g, 'Temper').replace(/HERO/g, 'Hero').replace(/ · /g, ', ').replace(/ — /g, ', ').replace(/([a-z])–([a-z])/g, '$1-$2');
  const split = s => { const [a, ...b] = String(s ?? '').split(' — '); return [tidy(a), tidy(b.join(', '))]; };
  const of = (o, k) => o[k + t('_en', '_fr')] ?? o[t('en', 'fr')];
  const count = (n, one, many) => n ? `${n} ${n > 1 ? many : one}` : '';

  let D;
  try {
    const r = await fetch('/media/portfolio/portfolio.json', { cache: 'no-cache' });
    if (!r.ok) throw 0;
    D = await r.json();
  } catch (e) {
    const say = () => { $('works').innerHTML = `<p style="grid-column:1/-1">${t('The portfolio did not load. Refresh the page to try again.', 'Le portfolio ne s’est pas chargé. Actualisez la page pour réessayer.')}</p>`; };
    say(); window.addEventListener('sc:lang', say); return;
  }

  const q = new URLSearchParams(location.search), STEP = 30;
  let cat = D.categories.some(c => c.id === q.get('cat')) ? q.get('cat') : 'all';
  let col = D.collections.some(c => c.slug === q.get('col')) ? q.get('col') : 'all';
  let best = col === 'all' && q.get('tier') !== 'all', shown = STEP, list = [];

  const filmCard = f => { const [a, b] = split(of(f, 'title')); return `<button class="film" data-film="${esc(f.id)}"><span class="pic"><img src="https://i.ytimg.com/vi/${esc(f.youtube_id)}/hqdefault.jpg" alt="" loading="lazy"></span><b>${esc(a)}</b><span>${esc(b)}${b ? ', ' : ''}${esc(f.year)}</span></button>`; };
  const photoCard = (p, i) => `<a href="${esc(p.full)}" data-i="${i}" style="--r:${(p.tw / p.th).toFixed(3)}"><img src="${esc(p.thumb)}" alt="${esc(tidy(p.alt))}" loading="lazy" decoding="async"></a>`;

  function works() {
    $('works').innerHTML = D.featured_projects.map(p => {
      const [a, b] = split(of(p, 'title'));
      return `<button class="work" data-work="${esc(p.slug)}"><span class="pic" style="display:block"><img src="${esc(p.cover_thumb)}" srcset="${esc(p.cover_thumb)} 800w, ${esc(p.cover_full)} 2000w" sizes="(max-width:620px) 96vw, 56vw" alt="${esc(tidy(p.cover_alt))}" loading="lazy"></span><b>${esc(a)}</b><span>${[b, count(p.photo_count, 'photo', 'photos'), count(p.film_count, 'film', 'films')].filter(Boolean).map(esc).join(', ')}</span></button>`;
    }).join('');
  }
  const films = () => { $('films-list').innerHTML = D.films.map(filmCard).join(''); };

  function archive() {
    const pool = D.photos.filter(p => !best || p.hero), inCat = pool.filter(p => cat === 'all' || p.cat === cat);
    const cols = D.collections.filter(c => inCat.some(p => p.collection === c.slug));
    if (!cols.some(c => c.slug === col)) col = 'all';
    list = inCat.filter(p => col === 'all' || p.collection === col);
    const b = (k, v, on, label) => `<button data-${k}="${esc(v)}" aria-pressed="${on}">${esc(label)}</button>`;
    $('tier').innerHTML = b('tier', 'best', best, `${t('Our selection', 'Notre sélection')} (${D.hero_count})`) + b('tier', 'all', !best, `${t('Everything', 'Tout')} (${D.total_photos})`);
    $('cats').innerHTML = b('cat', 'all', cat === 'all', t('All subjects', 'Tous les sujets')) + D.categories.map(c => b('cat', c.id, cat === c.id, tidy(of(c, '')))).join('');
    $('col').innerHTML = `<option value="all">${t('All projects', 'Tous les projets')}</option>` + cols.map(c => `<option value="${esc(c.slug)}"${c.slug === col ? ' selected' : ''}>${esc(tidy(of(c, '')))}</option>`).join('');
    photos();
  }
  function syncMore() {
    const left = Math.max(0, list.length - shown);
    const btn = $('more');
    btn.hidden = left <= 0;
    btn.disabled = left <= 0;
    if (left > 0) btn.textContent = t(`Show more (${left} left)`, `Afficher plus (${left} restantes)`);
  }
  function photos() {
    $('photos').innerHTML = list.slice(0, shown).map(photoCard).join('');
    syncMore();
  }
  document.querySelector('.filters').addEventListener('click', e => {
    const d = e.target.closest('button')?.dataset; if (!d) return;
    if (d.tier) best = d.tier === 'best'; if (d.cat) { cat = d.cat; col = 'all'; }
    shown = STEP; archive();
    document.querySelector(d.tier ? `[data-tier="${d.tier}"]` : `[data-cat="${d.cat}"]`).focus({ preventScroll: true });
  });
  $('col').onchange = e => { col = e.target.value; shown = STEP; archive(); };
  $('more').onclick = () => {
    if (shown >= list.length) { syncMore(); return; }
    const at = shown;
    shown = Math.min(list.length, shown + STEP);
    $('photos').insertAdjacentHTML('beforeend', list.slice(at, shown).map((p, i) => photoCard(p, at + i)).join(''));
    syncMore();
    $('photos').children[at]?.focus({ preventScroll: true });
  };

  /* photograph viewer */
  let set = [], at = 0;
  const view = $('view'), film = $('film'), project = $('project');
  function show(n) {
    at = (n + set.length) % set.length; const p = set[at], img = view.querySelector('img');
    img.src = p.full; img.alt = tidy(p.alt);
    view.querySelector('p').textContent = `${tidy(of(p, 'collection'))}, ${at + 1} ${t('of', 'sur')} ${set.length}`;
    new Image().src = set[(at + 1) % set.length].full;
  }
  const open = (photos, n) => { set = photos; words(); show(n); view.showModal(); };
  view.querySelector('.prev').onclick = () => show(at - 1);
  view.querySelector('.next').onclick = () => show(at + 1);
  view.addEventListener('keydown', e => { if (e.key === 'ArrowRight') show(at + 1); if (e.key === 'ArrowLeft') show(at - 1); });
  let x0 = 0;
  view.addEventListener('touchstart', e => { x0 = e.changedTouches[0].clientX; }, { passive: true });
  view.addEventListener('touchend', e => { const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 45) show(at + (dx < 0 ? 1 : -1)); }, { passive: true });
  $('photos').addEventListener('click', e => { const a = e.target.closest('a'); if (a && !e.metaKey && !e.ctrlKey) { e.preventDefault(); open(list, +a.dataset.i); } });

  /* film player: plays native self-hosted MP4 when available, otherwise YouTube nocookie + direct fallback link */
  const LOCAL_MP4 = {
    'temper-2018': ['/img/v4/c-temper.mp4', '/img/v4/c-temper.jpg'],
    'afffair-mbfw': ['/img/v4/c-afffair.mp4', '/img/v4/c-afffair.jpg'],
    'giovane-gentile-2017': ['/img/v4/c-gentile.mp4', '/img/v4/c-gentile.jpg'],
    'giovane-gentile-fw': ['/img/v4/c-gentile.mp4', '/img/v4/c-gentile.jpg'],
  };
  function play(id) {
    const f = D.films.find(f => f.id === id); if (!f) return;
    const [a, b] = split(of(f, 'title')); words();
    const loc = LOCAL_MP4[f.id];
    film.querySelector('.frame').innerHTML = loc
      ? `<video src="${esc(loc[0])}" poster="${esc(loc[1])}" controls autoplay playsinline style="width:100%;height:100%;object-fit:contain;background:#000"></video>`
      : `<iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(f.youtube_id)}?autoplay=1&rel=0" title="${esc(a)}" referrerpolicy="strict-origin-when-cross-origin" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>`;
    film.querySelector('h2').textContent = a;
    const desc = tidy(of(f, 'desc')) || b;
    const ytUrl = f.youtube_id ? `https://www.youtube.com/watch?v=${encodeURIComponent(f.youtube_id)}` : '';
    film.querySelector('p').innerHTML = esc(desc) + (ytUrl ? ` <a href="${ytUrl}" target="_blank" rel="noopener noreferrer" style="margin-left:10px;text-decoration:underline">${t('Watch on YouTube ↗', 'Voir sur YouTube ↗')}</a>` : '');
    film.showModal();
  }
  film.addEventListener('close', () => { film.querySelector('.frame').innerHTML = ''; });
  document.addEventListener('click', e => { const f = e.target.closest('[data-film]'); if (f) play(f.dataset.film); });

  /* one project */
  $('works').addEventListener('click', e => {
    const p = D.featured_projects.find(p => p.slug === e.target.closest('[data-work]')?.dataset.work); if (!p) return;
    const photos = D.photos.filter(x => p.collections.includes(x.collection)), fs = D.films.filter(f => p.film_ids.includes(f.id)), [a, b] = split(of(p, 'title'));
    words();
    project.querySelector('.in').innerHTML = `<div class="open"><h2>${esc(a)}</h2><div><p class="lead">${esc(tidy(of(p, 'summary')))}</p><div class="row"><a class="btn" href="/#book">${t('Book a shoot like this', 'Réserver un tournage semblable')}</a></div></div></div>${fs.length ? `<div class="films">${fs.map(filmCard).join('')}</div>` : ''}<div class="photos">${photos.map(photoCard).join('')}</div>`;
    project.querySelector('.photos').onclick = e => { const a = e.target.closest('a'); if (a && !e.metaKey && !e.ctrlKey) { e.preventDefault(); open(photos, +a.dataset.i); } };
    project.showModal(); project.scrollTop = 0;
  });

  function words() {
    document.querySelectorAll('dialog .x').forEach(b => { b.textContent = t('Close', 'Fermer'); b.onclick = () => b.closest('dialog').close(); });
    view.querySelector('.prev').textContent = t('Previous', 'Précédente'); view.querySelector('.next').textContent = t('Next', 'Suivante');
  }
  const all = () => { works(); films(); archive(); };
  all(); window.addEventListener('sc:lang', all);
  if (location.hash.length > 1) $(location.hash.slice(1))?.scrollIntoView(); // the sections grew after loading
  else if (q.get('cat') || q.get('col')) $('archive').scrollIntoView();
})();
