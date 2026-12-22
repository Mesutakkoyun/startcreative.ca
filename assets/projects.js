/* Start Creative — Interactive Portfolio, Signature Campaigns, Grouped Films & Lightbox */
(async function () {
  const esc = (s) => window.SC.esc(s);
  const lang = () => window.SC.getLang();

  let DATA = null;
  let activeCat = 'all';
  let activeCol = 'all';
  let heroOnly = true;
  let visibleCount = 30;
  let currentList = [];
  let lbItems = [];
  let lbIndex = 0;

  const $projects = document.getElementById('featuredProjects');
  const $filmGroups = document.getElementById('filmGroups');
  const $catTabs = document.getElementById('catTabs');
  const $subChips = document.getElementById('subChips');
  const $grid = document.getElementById('photoGrid');
  const $loadMore = document.getElementById('loadMoreWrap');
  const $tierHero = document.getElementById('tierHero');
  const $tierAll = document.getElementById('tierAll');

  // Read URL query params (?cat=fashion&col=afffair-menswear&tier=all)
  const params = new URLSearchParams(location.search);
  if (params.get('cat')) activeCat = params.get('cat');
  if (params.get('col')) { activeCol = params.get('col'); heroOnly = false; }
  if (params.get('tier') === 'all') heroOnly = false;

  try {
    const resp = await fetch('/media/portfolio/portfolio.json', { cache: 'no-cache' });
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    DATA = await resp.json();
  } catch (err) {
    $projects.innerHTML = '<p style="color:var(--mute)">Portfolio catalog is syncing — please refresh in a moment.</p>';
    return;
  }

  // Update stats ribbon
  const sP = document.getElementById('statPhotos');
  const sF = document.getElementById('statFilms');
  const sPr = document.getElementById('statProjects');
  if (sP) sP.textContent = DATA.total_photos;
  if (sF) sF.textContent = DATA.total_films;
  if (sPr) sPr.textContent = DATA.featured_projects.length;

  function renderProjects() {
    const l = lang();
    $projects.innerHTML = DATA.featured_projects.map(p => {
      const title = l === 'fr' ? p.title_fr : p.title_en;
      const scope = l === 'fr' ? p.scope_fr : p.scope_en;
      const summary = l === 'fr' ? p.summary_fr : p.summary_en;
      const filmBadge = p.film_count > 0
        ? `<span class="pill film">▶ ${p.film_count} ${p.film_count > 1 ? (l === 'fr' ? 'Films' : 'Films') : 'Film'}</span>`
        : '';
      const photoBadge = `<span class="pill">${p.photo_count} ${l === 'fr' ? 'Photos' : 'Photos'}</span>`;
      const ctaLabel = l === 'fr' ? 'Ouvrir le projet' : 'Open campaign';
      return `
        <article class="proj-card" data-proj="${esc(p.slug)}">
          <div class="proj-media">
            <img src="${esc(p.cover_thumb)}" alt="${esc(p.cover_alt)}" loading="lazy">
            <div class="proj-badges">${photoBadge}${filmBadge}</div>
          </div>
          <div class="proj-body">
            <div class="proj-scope">${esc(scope)}</div>
            <h3>${esc(title)}</h3>
            <p>${esc(summary)}</p>
            <div class="proj-foot"><span>${ctaLabel}</span><span class="arrow">→</span></div>
          </div>
        </article>`;
    }).join('');

    $projects.querySelectorAll('.proj-card').forEach(card => {
      card.addEventListener('click', () => openProjectModal(card.dataset.proj));
    });
  }

  function renderFilms() {
    const l = lang();
    const groups = [
      { key: 'commercial', en: 'Commercial & Fashion Films', fr: 'Films Commerciaux & Mode' },
      { key: 'documentary', en: 'Documentary & Brand Storytelling', fr: 'Documentaire & Récits de Marque' },
    ];
    $filmGroups.innerHTML = groups.map(g => {
      const list = DATA.films.filter(f => f.group === g.key);
      if (!list.length) return '';
      const heading = l === 'fr' ? g.fr : g.en;
      const countLbl = `${list.length} ${list.length > 1 ? 'Films' : 'Film'}`;
      return `
        <div>
          <div class="film-group-head"><h3>${esc(heading)}</h3><span>${countLbl}</span></div>
          <div class="films-grid">
            ${list.map(f => {
              const title = l === 'fr' ? f.title_fr : f.title_en;
              const desc = l === 'fr' ? f.desc_fr : f.desc_en;
              const thumb = `https://i.ytimg.com/vi/${esc(f.youtube_id)}/hqdefault.jpg`;
              return `
                <article class="film-card" data-film="${esc(f.id)}">
                  <div class="film-thumb">
                    <img src="${thumb}" alt="${esc(title)}" loading="lazy">
                    <div class="play-btn">▶</div>
                  </div>
                  <div class="film-meta">
                    <div class="film-client">${esc(f.client)} · ${esc(f.year)}</div>
                    <h4>${esc(title)}</h4>
                    <p>${esc(desc)}</p>
                  </div>
                </article>`;
            }).join('')}
          </div>
        </div>`;
    }).join('');

    $filmGroups.querySelectorAll('.film-card').forEach(card => {
      card.addEventListener('click', () => openCinema(card.dataset.film));
    });
  }

  function renderTabs() {
    const l = lang();
    const pool = heroOnly ? DATA.photos.filter(p => p.hero) : DATA.photos;
    const allLabel = l === 'fr' ? 'Tout' : 'All';
    const tabs = [{ id: 'all', label: allLabel, count: pool.length }].concat(
      DATA.categories.map(c => ({
        id: c.id,
        label: l === 'fr' ? c.fr : c.en,
        count: pool.filter(p => p.cat === c.id).length,
      }))
    );

    $catTabs.innerHTML = tabs.map(t => `
      <button class="tab-btn ${activeCat === t.id ? 'active' : ''}" data-cat="${esc(t.id)}">
        ${esc(t.label)} <small>${t.count}</small>
      </button>
    `).join('');

    $catTabs.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        activeCat = btn.dataset.cat;
        activeCol = 'all';
        visibleCount = 30;
        renderArchive();
      });
    });

    $tierHero.classList.toggle('active', heroOnly);
    $tierAll.classList.toggle('active', !heroOnly);
    $tierHero.textContent = (l === 'fr' ? 'Sélection HERO' : 'HERO Select') + ` (${DATA.hero_count})`;
    $tierAll.textContent = (l === 'fr' ? 'Archive Complète' : 'Full Archive') + ` (${DATA.total_photos})`;
  }

  function renderSubChips() {
    const l = lang();
    const basePool = DATA.photos.filter(p => (!heroOnly || p.hero) && (activeCat === 'all' || p.cat === activeCat));
    const counts = {};
    basePool.forEach(p => { counts[p.collection] = (counts[p.collection] || 0) + 1; });
    const cols = DATA.collections.filter(c => counts[c.slug] > 0 && (activeCat === 'all' || c.cat === activeCat));

    if (cols.length <= 1) {
      $subChips.innerHTML = '';
      return;
    }
    const allColLbl = l === 'fr' ? 'Toutes les séries' : 'All series';
    $subChips.innerHTML = `
      <button class="chip ${activeCol === 'all' ? 'active' : ''}" data-col="all">${allColLbl}</button>
      ${cols.map(c => `
        <button class="chip ${activeCol === c.slug ? 'active' : ''}" data-col="${esc(c.slug)}">
          ${esc(l === 'fr' ? c.fr : c.en)} (${counts[c.slug]})
        </button>
      `).join('')}
    `;

    $subChips.querySelectorAll('.chip').forEach(ch => {
      ch.addEventListener('click', () => {
        activeCol = ch.dataset.col;
        visibleCount = 30;
        renderGridOnly();
        $subChips.querySelectorAll('.chip').forEach(b => b.classList.toggle('active', b.dataset.col === activeCol));
      });
    });
  }

  function renderGridOnly() {
    const l = lang();
    currentList = DATA.photos.filter(p => {
      if (heroOnly && !p.hero) return false;
      if (activeCat !== 'all' && p.cat !== activeCat) return false;
      if (activeCol !== 'all' && p.collection !== activeCol) return false;
      return true;
    });

    const slice = currentList.slice(0, visibleCount);
    $grid.innerHTML = slice.map((p, idx) => {
      const colName = l === 'fr' ? p.collection_fr : p.collection_en;
      return `
        <a class="photo-tile" href="${esc(p.full)}" data-idx="${idx}">
          <img src="${esc(p.thumb)}" alt="${esc(p.alt)}" width="${p.tw}" height="${p.th}" loading="lazy" decoding="async">
          <div class="photo-overlay">
            <span class="photo-col">${esc(colName)}</span>
            <span class="photo-cap">${esc(p.alt)}</span>
          </div>
        </a>`;
    }).join('');

    $grid.querySelectorAll('.photo-tile').forEach(a => {
      a.addEventListener('click', e => {
        e.preventDefault();
        openLightbox(currentList, Number(a.dataset.idx));
      });
    });

    const rem = currentList.length - slice.length;
    if (rem > 0) {
      const lbl = l === 'fr'
        ? `Charger plus (${rem} restantes)`
        : `Load more (${rem} remaining)`;
      $loadMore.innerHTML = `<button class="btn ghost" id="loadMoreBtn">${lbl}</button>`;
      document.getElementById('loadMoreBtn').onclick = () => {
        visibleCount += 36;
        renderGridOnly();
      };
    } else {
      $loadMore.innerHTML = '';
    }
  }

  function renderArchive() {
    renderTabs();
    renderSubChips();
    renderGridOnly();
  }

  $tierHero.onclick = () => { heroOnly = true; visibleCount = 30; renderArchive(); };
  $tierAll.onclick = () => { heroOnly = false; visibleCount = 30; renderArchive(); };

  // Lightbox Modal
  const $lbModal = document.getElementById('lbModal');
  const $lbImg = document.getElementById('lbImg');
  const $lbTop = document.getElementById('lbMetaTop');
  const $lbCap = document.getElementById('lbCaption');

  function showLb() {
    const p = lbItems[lbIndex];
    if (!p) return;
    const l = lang();
    $lbImg.src = p.full;
    $lbImg.alt = p.alt;
    const colName = l === 'fr' ? p.collection_fr : p.collection_en;
    const catName = l === 'fr' ? p.cat_fr : p.cat_en;
    $lbTop.textContent = `${catName} · ${colName} · ${lbIndex + 1} / ${lbItems.length}`;
    $lbCap.textContent = p.alt;
  }

  function openLightbox(list, idx) {
    lbItems = list;
    lbIndex = idx;
    showLb();
    $lbModal.classList.add('open');
    $lbModal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
  }

  function closeLightbox() {
    $lbModal.classList.remove('open');
    $lbModal.setAttribute('aria-hidden', 'true');
    if (!document.getElementById('projModal').classList.contains('open')) {
      document.body.style.overflow = '';
    }
  }

  document.getElementById('lbClose').onclick = closeLightbox;
  document.getElementById('lbPrev').onclick = () => { lbIndex = (lbIndex - 1 + lbItems.length) % lbItems.length; showLb(); };
  document.getElementById('lbNext').onclick = () => { lbIndex = (lbIndex + 1) % lbItems.length; showLb(); };
  $lbModal.addEventListener('click', e => { if (e.target === $lbModal) closeLightbox(); });

  // Touch swipe in Lightbox
  let touchX = 0;
  $lbModal.addEventListener('touchstart', e => { touchX = e.changedTouches[0].screenX; }, { passive: true });
  $lbModal.addEventListener('touchend', e => {
    const dx = e.changedTouches[0].screenX - touchX;
    if (Math.abs(dx) > 45) {
      lbIndex = dx < 0 ? (lbIndex + 1) % lbItems.length : (lbIndex - 1 + lbItems.length) % lbItems.length;
      showLb();
    }
  }, { passive: true });

  // Cinema Video Modal
  const $cinemaModal = document.getElementById('cinemaModal');
  const $cinemaFrame = document.getElementById('cinemaFrame');
  const $cinemaTitle = document.getElementById('cinemaTitle');
  const $cinemaDesc = document.getElementById('cinemaDesc');
  const $cinemaVimeo = document.getElementById('cinemaVimeo');
  const $cinemaJump = document.getElementById('cinemaJumpPhotos');

  function openCinema(filmId) {
    const f = DATA.films.find(x => x.id === filmId);
    if (!f) return;
    const l = lang();
    $cinemaFrame.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${esc(f.youtube_id)}?autoplay=1&rel=0" title="${esc(f.title_en)}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>`;
    $cinemaTitle.textContent = l === 'fr' ? f.title_fr : f.title_en;
    $cinemaDesc.textContent = l === 'fr' ? f.desc_fr : f.desc_en;
    $cinemaVimeo.href = f.vimeo_url;
    $cinemaJump.onclick = () => {
      closeCinema();
      activeCat = 'all';
      activeCol = f.collection;
      heroOnly = false;
      visibleCount = 36;
      renderArchive();
      document.getElementById('archive').scrollIntoView({ behavior: 'smooth' });
    };
    $cinemaModal.classList.add('open');
    $cinemaModal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
  }

  function closeCinema() {
    $cinemaModal.classList.remove('open');
    $cinemaModal.setAttribute('aria-hidden', 'true');
    $cinemaFrame.innerHTML = '';
    document.body.style.overflow = '';
  }

  document.getElementById('cinemaClose').onclick = closeCinema;
  $cinemaModal.addEventListener('click', e => { if (e.target === $cinemaModal) closeCinema(); });

  // Signature Project Case Study Modal
  const $projModal = document.getElementById('projModal');
  const $projPanel = document.getElementById('projPanel');

  function openProjectModal(slug) {
    const p = DATA.featured_projects.find(x => x.slug === slug);
    if (!p) return;
    const l = lang();
    const colSet = new Set(p.collections);
    const photos = DATA.photos.filter(ph => colSet.has(ph.collection));
    const films = DATA.films.filter(f => p.film_ids.includes(f.id));
    const title = l === 'fr' ? p.title_fr : p.title_en;
    const scope = l === 'fr' ? p.scope_fr : p.scope_en;
    const summary = l === 'fr' ? p.summary_fr : p.summary_en;
    const bookLbl = l === 'fr' ? 'Réserver une production similaire' : 'Book a similar production';
    const viewAllLbl = l === 'fr' ? `Voir les ${photos.length} photos dans l'archive` : `Browse all ${photos.length} photos in archive`;

    const videosHtml = films.length ? `
      <div class="proj-modal-videos">
        ${films.map(f => `
          <div>
            <div style="font-size:13px;color:var(--accent2);font-weight:600;text-transform:uppercase;letter-spacing:.08em;margin-bottom:8px">
              ▶ ${esc(l === 'fr' ? f.title_fr : f.title_en)}
            </div>
            <div class="cinema-frame">
              <iframe src="https://www.youtube-nocookie.com/embed/${esc(f.youtube_id)}?rel=0" title="${esc(f.title_en)}" loading="lazy" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>
            </div>
          </div>`).join('')}
      </div>` : '';

    $projPanel.innerHTML = `
      <div class="proj-modal-head">
        <div>
          <div class="proj-scope" style="margin-bottom:8px">${esc(scope)}</div>
          <h2 style="font-size:clamp(26px,3.2vw,40px);margin-bottom:10px">${esc(title)}</h2>
          <p style="color:var(--mute);max-width:62ch">${esc(summary)}</p>
        </div>
        <a href="/booking/" class="btn sm">${bookLbl}</a>
      </div>
      ${videosHtml}
      <div class="proj-modal-grid">
        ${photos.slice(0, 24).map((ph, idx) => `
          <img src="${esc(ph.thumb)}" alt="${esc(ph.alt)}" data-pidx="${idx}" loading="lazy">
        `).join('')}
      </div>
      ${photos.length > 24 ? `<div style="text-align:center;margin-top:24px"><button class="btn ghost sm" id="projViewArchive">${viewAllLbl}</button></div>` : ''}
    `;

    $projPanel.querySelectorAll('.proj-modal-grid img').forEach(img => {
      img.addEventListener('click', () => openLightbox(photos, Number(img.dataset.pidx)));
    });
    const jumpBtn = document.getElementById('projViewArchive');
    if (jumpBtn) {
      jumpBtn.onclick = () => {
        closeProjectModal();
        activeCat = p.cat;
        activeCol = p.collections.length === 1 ? p.collections[0] : 'all';
        heroOnly = false;
        visibleCount = 48;
        renderArchive();
        document.getElementById('archive').scrollIntoView({ behavior: 'smooth' });
      };
    }

    $projModal.classList.add('open');
    $projModal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
  }

  function closeProjectModal() {
    $projModal.classList.remove('open');
    $projModal.setAttribute('aria-hidden', 'true');
    $projPanel.innerHTML = '';
    document.body.style.overflow = '';
  }

  document.getElementById('projClose').onclick = closeProjectModal;
  $projModal.addEventListener('click', e => { if (e.target === $projModal) closeProjectModal(); });

  // Keyboard navigation
  document.addEventListener('keydown', e => {
    if ($lbModal.classList.contains('open')) {
      if (e.key === 'Escape') closeLightbox();
      if (e.key === 'ArrowRight') { lbIndex = (lbIndex + 1) % lbItems.length; showLb(); }
      if (e.key === 'ArrowLeft') { lbIndex = (lbIndex - 1 + lbItems.length) % lbItems.length; showLb(); }
    } else if ($cinemaModal.classList.contains('open') && e.key === 'Escape') {
      closeCinema();
    } else if ($projModal.classList.contains('open') && e.key === 'Escape') {
      closeProjectModal();
    }
  });

  // Initial render + re-render on language change
  function renderAll() {
    renderProjects();
    renderFilms();
    renderArchive();
  }
  renderAll();
  window.addEventListener('sc:langchange', renderAll);
})();
