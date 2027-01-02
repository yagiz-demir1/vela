  // İmza görünümü: ürün sekmeleri, sırayla belirme, tarih çizgisi. Betik çalışmazsa sayfanın tamamı yine görünür.
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window);
  const again_ = el => { el.classList.remove('swap'); void el.offsetWidth; el.classList.add('swap'); };
  const ptabs = document.getElementById('ptabs'), pbtns = [...ptabs.children], panels = pbtns.map(b => document.getElementById(b.getAttribute('aria-controls')));
  const show = (at, moved) => {
    pbtns.forEach((b, i) => { b.setAttribute('aria-selected', i === at); b.tabIndex = i === at ? 0 : -1; panels[i].hidden = i !== at; });
    if (moved && !calm) { again_(panels[at]); panels[at].querySelectorAll('.win').forEach(again_); }
  };
  panels.forEach((p, i) => { p.setAttribute('role', 'tabpanel'); p.setAttribute('aria-labelledby', pbtns[i].id); });
  ptabs.hidden = false; ptabs.parentElement.classList.add('compact'); show(0);
  pbtns.forEach((b, at) => {
    b.addEventListener('click', () => show(at, true));
    b.addEventListener('keydown', e => {
      const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: pbtns.length - 1 }[e.key];
      if (to === undefined) return;
      e.preventDefault(); const next = (to + pbtns.length) % pbtns.length; pbtns[next].focus(); show(next, true);
    });
  });
  const line = document.querySelector('.marks'), events = document.querySelector('.history > .win');
  const fill = at => line.style.setProperty('--at', at / (marks.length - 1));
  fill(marks.findIndex(m => m.getAttribute('aria-pressed') === 'true'));
  marks.forEach((mark, at) => mark.addEventListener('click', () => {
    fill(at);
    if (calm) return;
    again_(events);
    const num = reads[at].querySelector('strong'), text = word(num.dataset.t), found = text.match(/\d+[.,]\d+/);
    if (!found) return;
    const mark_ = found[0].includes(',') ? ',' : '.', goal = parseFloat(found[0].replace(',', '.')), from = performance.now();
    const tick = t => {
      const u = Math.max(0, Math.min(1, (t - from) / 650)), now = (goal * (1 - (1 - u) ** 3)).toFixed(1).replace('.', mark_);
      if (reads[at].hidden) return;
      num.innerHTML = u < 1 ? text.replace(found[0], now) : word(num.dataset.t);
      if (u < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }));
  if (!calm) {
    for (const el of document.querySelectorAll('.luck, .tabs, .honest, .last')) {
      const beam = document.createElement('i'); beam.className = 'beam'; beam.setAttribute('aria-hidden', 'true'); el.before(beam);
    }
    const parts = document.querySelectorAll('.history > .kicker, .history > h2, .history > .lead, .marks button, .history > .win, .history > .note, .luck-grid > div > *, .luck-grid canvas, .how li, .features > h2, .ptabs, .all .card, .sub, .setup .card, .honest, .last > *, .beam');
    const seen = new IntersectionObserver(list => {
      let order = 0;
      for (const e of list) if (e.isIntersecting) {
        e.target.style.setProperty('--d', Math.min(order++, 5) * 80 + 'ms'); e.target.classList.add('seen'); seen.unobserve(e.target);
        // Belirme bitince gecikme kalkar ki üzerine gelme hareketleri beklemesin.
        if (!e.target.matches('.beam')) setTimeout(() => e.target.classList.remove('rv'), 1400);
      }
    }, { threshold: .08, rootMargin: '0px 0px -30px 0px' });
    for (const el of parts) { if (!el.matches('.beam')) el.classList.add('rv'); seen.observe(el); }
    document.body.classList.add('reveals');
    // Ekran dışındaki arka plan hareketleri durur.
    const rest = new IntersectionObserver(list => list.forEach(e => e.target.classList.toggle('paused', !e.isIntersecting)));
    for (const el of document.querySelectorAll('.hero, .last, .ticker')) rest.observe(el);
  }
