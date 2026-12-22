/* Adds posts published later by the studio's tool (/media/blog/posts.json) after the first guide */
(async () => {
  const list = document.getElementById('guides'), { esc } = window.SC;
  try {
    const r = await fetch('/media/blog/posts.json', { cache: 'no-cache' });
    const posts = r.ok ? (await r.json()).posts : [];
    const own = p => typeof p === 'string' && /^\/(?!\/)/.test(p); // only addresses on this site
    const html = (Array.isArray(posts) ? posts : []).filter(p => p && own(p.url)).map(p => `<a class="guide" href="${esc(p.url)}"><div class="pic"><img src="${esc(own(p.cover) ? p.cover : '/img/v4/share.jpg')}" alt="" loading="lazy"></div><div class="words"><h3>${esc(p.title)}</h3><p>${esc(p.excerpt)}</p><small>${esc(p.date)}</small></div></a>`).join('');
    list.firstElementChild.insertAdjacentHTML('afterend', html);
  } catch (e) { /* the guides already on the page stay */ }
})();
