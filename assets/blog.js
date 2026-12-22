/* Prepends daily AI-published studio posts (/media/blog/posts.json) at the top of the blog grid */
(async () => {
  const list = document.getElementById('guides'), { esc, t } = window.SC;
  if (!list) return;
  try {
    const r = await fetch('/media/blog/posts.json', { cache: 'no-cache' });
    const posts = r.ok ? (await r.json()).posts : [];
    const own = p => typeof p === 'string' && /^\/(?!\/)/.test(p);
    const html = (Array.isArray(posts) ? posts : [])
      .filter(p => p && own(p.url))
      .map(p => {
        // French text is optional in posts.json; the article itself is in English
        const fr = k => p[k + '_fr'] || p[k], min = parseInt(p.read_time) || 0;
        const line = (c, m) => [c, p.date, m].filter(Boolean).join(' · ');
        const two = (tag, en, f) => `<${tag} data-en="${esc(en)}" data-fr="${esc(f)}">${esc(t(en, f))}</${tag}>`;
        return `<a class="guide" href="${esc(p.url)}"><div class="pic"><img src="${esc(own(p.cover) ? p.cover : '/img/v4/share.jpg')}" alt="" loading="lazy"></div><div class="words">${two('h3', p.title, fr('title'))}${two('p', p.excerpt, fr('excerpt'))}${two('small', line(p.category, min && `${min} min read`), line(fr('category'), min && `${min} min de lecture, en anglais`))}</div></a>`;
      }).join('');
    if (html) list.insertAdjacentHTML('afterbegin', html);
  } catch (e) { /* static pillar guides remain visible */ }
})();
