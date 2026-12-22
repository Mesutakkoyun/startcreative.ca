/* Prepends daily AI-published studio posts (/media/blog/posts.json) at the top of the blog grid */
(async () => {
  const list = document.getElementById('guides'), { esc } = window.SC;
  if (!list) return;
  try {
    const r = await fetch('/media/blog/posts.json', { cache: 'no-cache' });
    const posts = r.ok ? (await r.json()).posts : [];
    const own = p => typeof p === 'string' && /^\/(?!\/)/.test(p);
    const html = (Array.isArray(posts) ? posts : [])
      .filter(p => p && own(p.url))
      .map(p => {
        const meta = [p.category, p.date, p.read_time].filter(Boolean).join(' · ');
        return `<a class="guide" href="${esc(p.url)}"><div class="pic"><img src="${esc(own(p.cover) ? p.cover : '/img/v4/share.jpg')}" alt="" loading="lazy"></div><div class="words"><h3>${esc(p.title)}</h3><p>${esc(p.excerpt)}</p><small>${esc(meta)}</small></div></a>`;
      }).join('');
    if (html) list.insertAdjacentHTML('afterbegin', html);
  } catch (e) { /* static pillar guides remain visible */ }
})();
