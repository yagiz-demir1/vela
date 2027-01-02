# Adresler yalnız burada. Adsız depo açılınca REPO'yu değiştir, SHOW_GITHUB=True yap ve yeniden çalıştır.
import json
from pathlib import Path
REPO="yagiz-demir1/vela"
SHOW_DOWNLOAD=True  # düğme /download'a gider; GitHub adresi yalnız sunucudaki aktarıcıda (ADDRESS)
SHOW_GITHUB=False  # depo adı ve commit geçmişi sahibinin adını gösteriyor
GH="https://github.com/"+REPO
DL="/download"
ADDRESS=GH+"/releases/latest/download/Velmast.exe"
OUT=Path(__file__).resolve().parent/"site"
GHI='<svg viewBox="0 0 16 16" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>'
DLI='<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m-5-5 5 5 5-5M4 20h16"/></svg>'
WEBI='<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></svg>'
CSS=r'''  /* Gece denizi: tek tema. Yelken yeşili ve mercan logodan. Düzen: büyük giriş + pencere görüntüsü, canlı şans testi, dönüşümlü bölümler. */
  :root { --sea:#071a1f; --deep:#04121a; --panel:#0d262c; --line:#1f434a; --foam:#eef6f4; --mist:#9fbdba; --sail:#4fd1bf; --coral:#ff6f66;
    --display:"Bricolage Grotesque",system-ui,sans-serif; --body:"Instrument Sans",system-ui,"Segoe UI",sans-serif; color-scheme:dark; }
  * { box-sizing:border-box; }
  html { scroll-behavior:smooth; }
  body { margin:0; background:var(--sea); color:var(--foam); font:17px/1.6 var(--body); overflow-x:hidden; }
  a { color:var(--sail); }
  a:focus-visible, button:focus-visible, summary:focus-visible { outline:3px solid var(--foam); outline-offset:3px; }
  .wrap { max-width:74rem; margin:0 auto; padding:0 22px; }
  h1,h2,h3 { font-family:var(--display); text-wrap:balance; margin:0; }
  h2 { font-size:clamp(1.9rem,4.5vw,3rem); line-height:1.08; font-weight:800; letter-spacing:-.02em; }
  h3 { font-size:clamp(1.35rem,2.4vw,1.8rem); line-height:1.2; font-weight:800; }
  p { margin:12px 0 0; max-width:60ch; }
  nav { display:flex; align-items:center; gap:22px; padding-top:18px; padding-bottom:18px; }
  nav .brand { display:flex; align-items:center; gap:10px; font:800 1.35rem var(--display); margin-right:auto; }
  nav img { width:38px; height:38px; }
  nav a { color:var(--foam); text-decoration:none; font-weight:500; display:inline-flex; align-items:center; gap:7px; }
  nav a:hover { color:var(--sail); }
  .hero { position:relative; text-align:center; padding:56px 0 0; background:radial-gradient(70% 55% at 50% 0%,#15545a 0%,transparent 70%); }
  h1 { font-size:clamp(2.4rem,6.4vw,4.8rem); line-height:.98; font-weight:800; letter-spacing:-.035em; margin:0 auto; max-width:20ch; }
  h1 em { font-style:normal; color:var(--sail); }
  .lead { font-size:clamp(1.05rem,2vw,1.3rem); color:var(--mist); margin:22px auto 0; max-width:56ch; }
  .actions { display:flex; flex-wrap:wrap; gap:14px; justify-content:center; margin-top:32px; }
  .btn { display:inline-flex; align-items:center; gap:14px; padding:14px 26px; border-radius:14px; text-decoration:none; font-weight:700; font-size:1.08rem; line-height:1.25; text-align:left; transition:transform .15s, box-shadow .15s; }
  .btn small { display:block; font-weight:400; font-size:.8rem; opacity:.8; }
  .btn:hover { transform:translateY(-2px); }
  .primary { background:var(--sail); color:#032521; box-shadow:0 10px 34px rgba(79,209,191,.32); }
  .ghost { border:1px solid var(--line); background:var(--panel); color:var(--foam); }
  .ghost:hover { border-color:var(--sail); }
  .soon { border:1px dashed var(--mist); color:var(--mist); cursor:default; }
  .soon:hover { transform:none; }
  .note { font-size:.92rem; color:var(--mist); margin:18px auto 0; }
  .win { margin:0; border:1px solid var(--line); border-radius:14px; overflow:hidden; background:#0b0b0b; box-shadow:0 30px 70px rgba(0,0,0,.5); }
  .bar { display:flex; align-items:center; gap:7px; padding:9px 14px; background:var(--panel); font-size:.82rem; color:var(--mist); }
  .bar i { width:10px; height:10px; border-radius:50%; background:var(--line); }
  .bar span { margin-left:8px; }
  .win img { display:block; width:100%; height:auto; }
  .zoom { display:block; cursor:zoom-in; }
  .hero .win { margin:56px auto 0; max-width:66rem; text-align:left; position:relative; z-index:1; }
  .waves { display:block; width:100%; height:90px; margin-top:-50px; }
  .luck { background:var(--deep); padding:72px 0; }
  .luck-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.6fr); gap:40px; align-items:center; }
  canvas { display:block; width:100%; height:340px; border:1px solid var(--line); border-radius:14px; background:var(--sea); }
  .again { margin-top:22px; font:700 1rem var(--body); padding:12px 20px; border-radius:12px; border:1px solid var(--coral); background:transparent; color:var(--foam); cursor:pointer; }
  .again:hover { background:var(--coral); color:#2b0503; }
  .result { font:800 1.5rem var(--display); color:var(--coral); font-variant-numeric:tabular-nums; }
  .features { padding:88px 0 0; }
  .feat { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,2fr); gap:44px; align-items:center; margin-top:76px; }
  .feat.flip .txt { order:2; }
  .feat.flip { grid-template-columns:minmax(0,2fr) minmax(0,1fr); }
  .feat .txt p { color:var(--mist); }
  .stack { display:grid; gap:18px; }
  .chips { display:flex; flex-wrap:wrap; gap:10px; margin:56px 0 0; padding:0; list-style:none; }
  .chips li { border:1px solid var(--line); border-radius:999px; padding:8px 16px; background:var(--panel); font-size:.95rem; }
  .honest { margin-top:96px; border:1px solid var(--coral); border-radius:18px; padding:34px; display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.3fr); gap:32px; }
  .honest ul { margin:0; padding-left:20px; }
  .honest li { margin-bottom:8px; }
  .setup { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:24px; margin-top:96px; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:18px; padding:30px; }
  .card ol { list-style:none; counter-reset:s; padding:0; margin:20px 0 0; }
  .card li { counter-increment:s; position:relative; padding-left:46px; margin-bottom:16px; }
  .card li::before { content:counter(s); position:absolute; left:0; top:-1px; width:30px; height:30px; border-radius:50%; border:1.5px solid var(--sail); color:var(--sail); display:grid; place-items:center; font:800 .95rem var(--display); }
  .small { font-size:.9rem; color:var(--mist); }
  code { font-family:ui-monospace,Consolas,monospace; font-size:.88em; overflow-wrap:anywhere; }
  pre { background:var(--deep); border-radius:10px; padding:12px 14px; overflow-x:auto; }
  summary { cursor:pointer; font-weight:700; margin-top:18px; }
  .last { text-align:center; padding:104px 0 80px; }
  .links { margin-top:24px; font-size:.92rem; color:var(--mist); }
  .links code { user-select:all; }
  footer { border-top:1px solid var(--line); padding:22px 0 40px; font-size:.9rem; color:var(--mist); }
  .social { display:flex; gap:12px; list-style:none; padding:0; margin:16px 0 0; max-width:none; }
  .social a { display:grid; place-items:center; width:44px; height:44px; border:1px solid var(--line); border-radius:50%; color:var(--foam); }
  .social a:hover { color:var(--sail); border-color:var(--sail); }
  dialog { border:0; padding:0; background:transparent; max-width:96vw; max-height:94vh; overflow:auto; }
  dialog img { display:block; width:min(96vw,1600px); height:auto; cursor:zoom-out; border-radius:10px; }
  dialog::backdrop { background:rgba(2,10,14,.9); }

  /* Hareket: yalnız transform, opacity ve clip-path (telefonda akıcı kalsın). Hareketi azalt seçiliyse hiçbiri çalışmaz. */
  nav.top { position:sticky; top:0; z-index:20; max-width:none; padding-left:max(22px,calc((100% - 74rem)/2 + 22px)); padding-right:max(22px,calc((100% - 74rem)/2 + 22px)); transition:background .3s, box-shadow .3s; }
  nav.top.stuck { background:rgba(4,18,26,.92); box-shadow:0 8px 24px rgba(0,0,0,.35); }
  [id] { scroll-margin-top:84px; }
  .zoom { overflow:hidden; }
  @media (prefers-reduced-motion:no-preference) {
    @keyframes rise { from { opacity:0; transform:translateY(28px); } to { opacity:1; transform:none; } }
    @keyframes sail-in { from { opacity:0; transform:translateY(60px) scale(.96); } to { opacity:1; transform:none; } }
    @keyframes drift { to { transform:translateX(-400px); } }
    @keyframes bob { 0%,100% { transform:translateY(0) rotate(-3deg); } 50% { transform:translateY(-4px) rotate(3deg); } }
    @keyframes glow { 0%,100% { opacity:.55; transform:scale(1); } 50% { opacity:1; transform:scale(1.08); } }
    @keyframes shine { 0%,70% { transform:translateX(-120%); } 100% { transform:translateX(120%); } }
    @keyframes pop { from { opacity:0; transform:scale(.94); } to { opacity:1; transform:none; } }
    h1, .lead, .actions, .note { animation:rise .8s cubic-bezier(.2,.7,.2,1) both; }
    .lead { animation-delay:.12s; } .actions { animation-delay:.24s; } .note { animation-delay:.36s; }
    .hero .win { animation:sail-in 1.1s .4s cubic-bezier(.2,.7,.2,1) both; }
    nav .brand img { animation:bob 4.5s ease-in-out infinite; transform-origin:50% 90%; }
    .hero::before { content:""; position:absolute; left:15%; right:15%; top:0; height:420px; background:radial-gradient(closest-side,rgba(79,209,191,.16),transparent); animation:glow 7s ease-in-out infinite; pointer-events:none; }
    .waves .w { animation:drift 9s linear infinite; }
    .waves .w2 { animation-duration:15s; animation-direction:reverse; }
    .primary { position:relative; overflow:hidden; }
    .primary::after { content:""; position:absolute; inset:0; background:linear-gradient(105deg,transparent 35%,rgba(255,255,255,.55) 50%,transparent 65%); animation:shine 4s ease-in-out infinite; }
    .win { transition:transform .35s cubic-bezier(.2,.7,.2,1), box-shadow .35s; }
    .win img { transition:transform .6s cubic-bezier(.2,.7,.2,1); }
    @media (hover:hover) {
      .feat .win:hover { transform:translateY(-6px); box-shadow:0 40px 80px rgba(0,0,0,.6); }
      .zoom:hover img { transform:scale(1.035); }
      .chips li:hover { transform:translateY(-3px); border-color:var(--sail); }
    }
    .chips li { transition:transform .2s, border-color .2s; }
    nav a { transition:color .2s; }
    dialog[open] { animation:pop .25s ease-out; }
    /* Kaydırdıkça belirme: desteklemeyen tarayıcıda her şey baştan görünür. */
    @supports (animation-timeline:view()) {
      @keyframes from-left { from { opacity:0; transform:translateX(-48px); } to { opacity:1; transform:none; } }
      @keyframes from-right { from { opacity:0; transform:translateX(48px); } to { opacity:1; transform:none; } }
      .luck h2, .luck-grid canvas, .features > h2, .honest, .card, .last > * { animation:rise linear both; animation-timeline:view(); animation-range:entry 0% entry 80%; }
      .feat .txt, .feat.flip > .win, .feat.flip > .stack { animation:from-left linear both; animation-timeline:view(); animation-range:entry 0% cover 30%; }
      .feat.flip .txt, .feat:not(.flip) > .win { animation:from-right linear both; animation-timeline:view(); animation-range:entry 0% cover 30%; }
      main, .luck { overflow-x:clip; }
    }
  }
  @media (max-width:880px) {
    .luck-grid,.feat,.feat.flip,.honest,.setup { grid-template-columns:minmax(0,1fr); }
    .feat.flip .txt { order:0; }
    .feat { gap:20px; margin-top:56px; }
    nav .opt { display:none; }
    canvas { height:260px; }
    .btn { width:100%; max-width:22rem; }
    .honest,.card { padding:22px; }
  }
  @media (prefers-reduced-motion:reduce) { html { scroll-behavior:auto; } .btn { transition:none; } }
  .lang { position:relative; font:500 .95rem var(--body); }
  .lang button { font:inherit; color:var(--foam); cursor:pointer; }
  #lang-btn { display:flex; align-items:center; gap:9px; background:var(--panel); border:1px solid var(--line); border-radius:999px; padding:8px 14px 8px 16px; transition:border-color .2s; }
  #lang-btn::after { content:""; width:6px; height:6px; border:solid var(--sail); border-width:0 2px 2px 0; transform:translateY(-2px) rotate(45deg); transition:transform .2s; }
  #lang-btn[aria-expanded="true"]::after { transform:translateY(2px) rotate(225deg); }
  #lang-btn:hover, #lang-btn[aria-expanded="true"] { border-color:var(--sail); }
  .lang button:focus-visible { outline:2px solid var(--sail); outline-offset:2px; }
  .lang-menu { position:absolute; right:0; top:calc(100% + 8px); min-width:11rem; padding:6px; background:var(--panel); border:1px solid var(--line); border-radius:14px; box-shadow:0 18px 40px rgba(0,0,0,.5); animation:lang-in .16s ease-out; }
  .lang-menu[hidden] { display:none; }
  .lang-menu button { display:flex; justify-content:space-between; align-items:center; gap:16px; width:100%; text-align:left; background:none; border:0; border-radius:9px; padding:10px 12px; }
  .lang-menu button:hover, .lang-menu button:focus-visible { background:rgba(79,209,191,.14); outline:none; }
  .lang-menu button[aria-checked="true"] { color:var(--sail); font-weight:700; }
  .lang-menu button[aria-checked="true"]::after { content:"✓"; }
  @keyframes lang-in { from { opacity:0; transform:translateY(-6px); } }
  @media (prefers-reduced-motion:reduce) { .lang-menu { animation:none; } #lang-btn::after { transition:none; } }
  nav.top { padding-top:12px; padding-bottom:12px; }
  @media (max-width:880px) { nav { gap:12px; } }
  /* Süs: yıldızlar, ışıltılı başlık, eğik ana görüntü, imleç ışığı, ilerleme çizgisi, dönen para. */
  .stars { position:absolute; inset:0 0 auto 0; width:100%; height:520px; pointer-events:none; -webkit-mask-image:linear-gradient(#000 55%,transparent); mask-image:linear-gradient(#000 55%,transparent); }
  .hero .wrap { position:relative; }
  h1 em { background:linear-gradient(100deg,var(--sail) 20%,#eef6f4 40%,var(--coral) 55%,var(--sail) 80%); background-size:250% 100%; -webkit-background-clip:text; background-clip:text; color:transparent; }
  .hero .win { border-color:#2d6a70; box-shadow:0 30px 70px rgba(0,0,0,.55),0 0 90px rgba(79,209,191,.22); }
  .progress { position:fixed; left:0; top:0; z-index:30; height:3px; width:100%; transform-origin:0 50%; transform:scaleX(0); background:linear-gradient(90deg,var(--sail),var(--coral)); pointer-events:none; }
  .coin { display:inline-block; width:54px; height:54px; margin-bottom:14px; border-radius:50%; background:radial-gradient(circle at 35% 30%,#ffd9a8,#ff9f6b 45%,#c94a45); box-shadow:0 0 0 3px rgba(255,255,255,.18) inset,0 8px 24px rgba(255,111,102,.35); }
  .coin::after { content:"?"; display:grid; place-items:center; height:100%; font:800 1.6rem var(--display); color:#4a1210; }
  .feat h3::before { content:""; display:block; width:46px; height:4px; margin-bottom:14px; border-radius:4px; background:linear-gradient(90deg,var(--sail),var(--coral)); }
  .card, .honest { position:relative; }
  .card { background:linear-gradient(160deg,#123740,var(--panel) 45%); }
  .card::before { content:""; position:absolute; left:28px; right:28px; top:-1px; height:2px; background:linear-gradient(90deg,transparent,var(--sail),transparent); }
  .card li::before { background:rgba(79,209,191,.14); }
  .honest { background:radial-gradient(80% 120% at 100% 0%,rgba(255,111,102,.12),transparent 60%); }
  .chips li::before { content:""; display:inline-block; width:7px; height:7px; margin-right:9px; border-radius:50%; background:var(--sail); vertical-align:middle; }
  .chips li:nth-child(even)::before { background:var(--coral); }
  @media (hover:hover) {
    .card::after, .honest::after, .win::after { content:""; position:absolute; inset:0; border-radius:inherit; pointer-events:none; opacity:0; transition:opacity .3s; background:radial-gradient(260px circle at var(--mx,50%) var(--my,50%),rgba(79,209,191,.14),transparent 70%); }
    .win { position:relative; }
    .card:hover::after, .honest:hover::after, .win:hover::after { opacity:1; }
  }
  @media (prefers-reduced-motion:no-preference) {
    @keyframes twinkle { 0%,100% { opacity:.15; } 50% { opacity:.9; } }
    @keyframes sheen { to { background-position:-250% 0; } }
    @keyframes flip { to { transform:rotateY(1800deg); } }
    @keyframes float { 0%,100% { translate:0 0; } 50% { translate:0 -7px; } }
    .stars circle { animation:twinkle 4s ease-in-out infinite; }
    .stars circle:nth-child(3n) { animation-duration:6s; animation-delay:-2s; }
    .stars circle:nth-child(4n) { animation-delay:-3s; }
    h1 em { animation:sheen 7s linear infinite; }
    .coin { animation:float 3.5s ease-in-out infinite; }
    .coin.spin { animation:flip 1.6s cubic-bezier(.2,.7,.2,1); }
    @supports (animation-timeline:view()) {
      @keyframes level { from { transform:perspective(1400px) rotateX(14deg) scale(.95); } to { transform:none; } }
      @keyframes fill { to { transform:scaleX(1); } }
      .hero .wrap > .win { animation:level linear both; animation-timeline:scroll(); animation-range:0 420px; transform-origin:50% 0; }
      .progress { animation:fill linear both; animation-timeline:scroll(); }
    }
  }
  /* Nasıl çalışır + her şey (25.12) */
  .how { list-style:none; counter-reset:h; margin:34px 0 0; padding:0; display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:18px; }
  .how li { counter-increment:h; border-top:2px solid var(--line); padding-top:14px; color:var(--mist); font-size:.95rem; }
  .how li::before { content:counter(h); display:block; font:800 2rem var(--display); color:var(--sail); }
  .how strong { display:block; color:var(--foam); font-size:1.05rem; }
  .all { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:20px; margin-top:34px; }
  .all .card { padding:24px; }
  .all ul { margin:14px 0 0; padding-left:18px; color:var(--mist); font-size:.95rem; }
  .all li { margin-bottom:8px; padding-left:0; }
  .all li::before { content:none; }
  .all li::marker { color:var(--sail); }
  .all strong { color:var(--foam); }
  .sub { margin-top:96px; }
  @media (max-width:980px) { .all { grid-template-columns:repeat(2,minmax(0,1fr)); } .how { grid-template-columns:repeat(2,minmax(0,1fr)); } }
  @media (max-width:640px) { .all { grid-template-columns:minmax(0,1fr); } .how { grid-template-columns:minmax(0,1fr); } .all .card { padding:20px; } }
  @media (prefers-reduced-motion:no-preference) { @supports (animation-timeline:view()) { .how li, .sub { animation:rise linear both; animation-timeline:view(); animation-range:entry 0% entry 80%; } } }
'''
JS=r'''  const box = document.getElementById('box'), big = document.getElementById('big');
  for (const a of document.querySelectorAll('.zoom')) a.addEventListener('click', e => {
    if (innerWidth < 700) return;
    e.preventDefault(); big.src = a.getAttribute('href'); big.alt = a.firstElementChild.alt; box.showModal();
  });
  box.addEventListener('click', () => box.close());

  const canvas = document.getElementById('paths'), result = document.getElementById('result');
  let lines = [], best = 0, raf = 0, wins = 0;
  // Dil: varsayılan İngilizce; sayfadaki metin İngilizce yazılıdır, Türkçe ve Almanca buradan yerine konur. Seçim tarayıcıda kalır.
  let lang = 'en';
  const texts = [...document.querySelectorAll('[data-t]')], attrs = [...document.querySelectorAll('[data-ta]')];
  const EN = {};
  for (const el of texts) EN[el.dataset.t] = el.innerHTML;
  for (const el of attrs) for (const pair of el.dataset.ta.split(';')) {
    const [name, key] = pair.split(':'); EN[key] = el.getAttribute(name);
  }
  const word = key => (I18N[lang] || {})[key] ?? EN[key] ?? I18N.en[key];
  function say() { if (wins) result.textContent = word('result').replace('{n}', wins); }
  function setLang(code) {
    lang = I18N[code] ? code : 'en';
    document.documentElement.lang = lang;
    for (const el of texts) el.innerHTML = word(el.dataset.t);
    for (const el of attrs) for (const pair of el.dataset.ta.split(';')) {
      const [name, key] = pair.split(':'); el.setAttribute(name, word(key));
    }
    document.querySelectorAll('#lang-menu button').forEach(i => i.setAttribute('aria-checked', i.dataset.lang === lang));
    const name = document.querySelector(`#lang-menu [data-lang="${lang}"]`).textContent;
    document.getElementById('lang-now').textContent = name;
    document.getElementById('lang-btn').setAttribute('aria-label', 'Language: ' + name);
    say();
  }
  const langBox = document.getElementById('lang'), btn = document.getElementById('lang-btn'), menu = document.getElementById('lang-menu');
  const items = [...menu.children];
  const openMenu = (open, back) => {
    menu.hidden = !open; btn.setAttribute('aria-expanded', open);
    if (open) items.find(i => i.getAttribute('aria-checked') === 'true').focus(); else if (back) btn.focus();
  };
  btn.addEventListener('click', () => openMenu(menu.hidden));
  items.forEach(item => item.addEventListener('click', () => {
    const code = item.dataset.lang, apply = () => setLang(code);
    // Dil değişince metin yumuşakça geçer; desteklemeyen tarayıcıda ve az hareket isteyende anında değişir.
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !document.startViewTransition) apply(); else document.startViewTransition(apply);
    try { localStorage.setItem('velmast.lang', code); } catch { /* saklanamazsa yalnız bu açılışta geçerli */ }
    openMenu(false, true);
  }));
  langBox.addEventListener('keydown', e => {
    if (menu.hidden) { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); openMenu(true); } return; }
    if (e.key === 'Escape') { openMenu(false, true); return; }
    if (e.key === 'Tab') { openMenu(false); return; }
    const at = items.indexOf(document.activeElement);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); items[(to + items.length) % items.length].focus(); }
  });
  document.addEventListener('pointerdown', e => { if (!langBox.contains(e.target)) openMenu(false); });
  try { setLang(localStorage.getItem('velmast.lang') || 'en'); } catch { setLang('en'); }
  const DAYS = 120;
  function toss() {
    lines = Array.from({ length: 200 }, () => {
      let v = 0; const p = [0];
      for (let i = 0; i < DAYS; i++) { v += Math.random() < .5 ? 1 : -1; p.push(v); }
      return p;
    });
    best = lines.reduce((b, l, i) => l[DAYS] > lines[b][DAYS] ? i : b, 0);
    wins = (DAYS + lines[best][DAYS]) / 2;
    say();
  }
  let ctx, W, H, top_ = 30;
  function setup() {
    const r = Math.min(devicePixelRatio || 1, 2); W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = W * r; canvas.height = H * r; ctx = canvas.getContext('2d'); ctx.scale(r, r);
    top_ = Math.max(30, ...lines.map(l => Math.max(...l.map(Math.abs))));
  }
  function segment(l, from, to, color, width) {
    ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = width;
    for (let i = from; i <= to; i++) ctx.lineTo(10 + (W - 20) * i / DAYS, H / 2 - l[i] / top_ * (H / 2 - 12));
    ctx.stroke();
  }
  function paint(from, to) {
    lines.forEach(l => segment(l, from, to, 'rgba(159,189,186,.13)', 1));
    segment(lines[best], from, to, '#e5b26f', 2.6);
  }
  function draw() { setup(); paint(0, DAYS); }
  function run(animate) {
    cancelAnimationFrame(raf); toss();
    if (!animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return draw();
    setup();
    let done = 0; const start = performance.now();
    const step = t => {
      const u = Math.max(0, Math.min(DAYS, Math.round((t - start) / 1600 * DAYS)));
      if (u > done) { paint(done, u); done = u; }
      if (done < DAYS) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  }
  run(false);
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches && 'IntersectionObserver' in window) {
    const seen = new IntersectionObserver(es => { if (es[0].isIntersecting) { seen.disconnect(); run(true); } }, { threshold: .5 });
    seen.observe(canvas);
  }
  const tabs = [...document.querySelectorAll('#tabs [role="tab"]')], row = document.getElementById('tabs');
  const pick = id => tabs.forEach(tab => {
    const on = tab.getAttribute('aria-controls') === id;
    tab.setAttribute('aria-selected', on); tab.tabIndex = on ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !on;
  });
  tabs.forEach((tab, at) => {
    tab.addEventListener('click', () => pick(tab.getAttribute('aria-controls')));
    tab.addEventListener('keydown', e => {
      const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (to === undefined) return;
      e.preventDefault(); const next = tabs[(to + tabs.length) % tabs.length]; next.focus(); next.click();
    });
  });
  for (const link of document.querySelectorAll('a[href="#features"], a[href="#setup"]')) link.addEventListener('click', e => {
    e.preventDefault(); pick(link.getAttribute('href').slice(1)); slide(); row.scrollIntoView();
  });
  pick(location.hash === '#setup' ? 'setup' : 'features');
  // Seçili sekmenin arkasındaki yuvarlak, sekmeden sekmeye kayar.
  const pill = document.createElement('span'); pill.className = 'pill'; pill.setAttribute('aria-hidden', 'true');
  row.append(pill); row.classList.add('sliding');
  const slide = () => {
    const on = tabs.find(tab => tab.getAttribute('aria-selected') === 'true');
    pill.style.width = on.offsetWidth + 'px'; pill.style.height = on.offsetHeight + 'px';
    pill.style.transform = `translate(${on.offsetLeft}px, ${on.offsetTop}px)`;
  };
  tabs.forEach(tab => tab.addEventListener('click', slide));
  if ('ResizeObserver' in window) { const watch = new ResizeObserver(slide); [row, ...tabs].forEach(el => watch.observe(el)); }
  const marks = [...document.querySelectorAll('.marks button')], reads = [...document.querySelectorAll('.readout')];
  marks.forEach((mark, at) => mark.addEventListener('click', () => {
    marks.forEach((m, i) => { m.setAttribute('aria-pressed', i === at); reads[i].hidden = i !== at; });
  }));
  const bar = document.querySelector('nav.top'), stuck = () => bar.classList.toggle('stuck', scrollY > 10);
  addEventListener('scroll', stuck, { passive: true }); stuck();
  const coin = document.getElementById('coin');
  document.getElementById('again').addEventListener('click', () => { run(true); coin.classList.remove('spin'); void coin.offsetWidth; coin.classList.add('spin'); });
  coin.addEventListener('animationend', e => { if (e.animationName === 'flip') coin.classList.remove('spin'); });
  if (matchMedia('(hover: hover)').matches) for (const el of document.querySelectorAll('.card, .honest, .win, .ruler')) el.addEventListener('pointermove', e => {
    const r = el.getBoundingClientRect(); el.style.setProperty('--mx', (e.clientX - r.left) + 'px'); el.style.setProperty('--my', (e.clientY - r.top) + 'px');
  });
  let wide = canvas.clientWidth; addEventListener('resize', () => { if (canvas.clientWidth !== wide) { wide = canvas.clientWidth; cancelAnimationFrame(raf); draw(); } });
'''
# Sayfanın bütün metinleri: anahtar -> (İngilizce, Türkçe, Almanca). Varsayılan İngilizce.
S={}
def t(key,en,tr,de):
    S[key]=(en,tr,de); return f'data-t="{key}"'
def T(tag,key,en,tr,de,attrs=''):
    return f'<{tag} {t(key,en,tr,de)}{attrs}>{en}</{tag}>'
def A(name,key,en,tr,de):
    S[key]=(en,tr,de); return f'{name}="{en}" data-ta="{name}:{key}"'

# Tarayici surumu acilinca: asagidaki satiri <a class="btn ghost" href="https://app.velmast.com">...</a> yap.
WEB=(f'<span class="btn soon" data-app="https://app.velmast.com">{WEBI}'+T('span','web',
     'Open in your browser<small>coming soon · invite only</small>','Programı tarayıcıda aç<small>yakında · yalnız davetliler</small>',
     'Im Browser öffnen<small>bald · nur auf Einladung</small>')+'</span>')
DLTEXT=('Download for Windows<small>Velmast.exe · about 70 MB · free</small>','Windows için indir<small>Velmast.exe · yaklaşık 70 MB · ücretsiz</small>',
        'Für Windows herunterladen<small>Velmast.exe · ca. 70 MB · kostenlos</small>') if SHOW_DOWNLOAD else (
        'Download for Windows<small>coming soon</small>','Windows için indir<small>yakında</small>','Für Windows herunterladen<small>bald</small>')
DLBTN=(f'<a class="btn primary" href="{DL}">{DLI}' if SHOW_DOWNLOAD else f'<span class="btn soon">{DLI}')+T('span','download',*DLTEXT)+('</a>' if SHOW_DOWNLOAD else '</span>')
GHBTN=f'<a class="btn ghost" href="{GH}">{GHI}'+T('span','ghbtn','View on GitHub<small>source and releases</small>','GitHub\'da gör<small>kaynak kod ve sürümler</small>','Auf GitHub ansehen<small>Quellcode und Versionen</small>')+'</a>' if SHOW_GITHUB else ''
NAV=f'<a href="{GH}">{GHI}GitHub</a>' if SHOW_GITHUB else ''
FOOT=f' · <a href="{GH}">GitHub</a>' if SHOW_GITHUB else ''
# Yalniz acilmis hesaplar. TikTok/YouTube/LinkedIn acilinca buraya bir satir (ad, adres, simge) eklenir.
ICON='<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" '
SOCIAL=[
    ('Instagram','https://www.instagram.com/velmastapp/',ICON+'fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.2" cy="6.8" r=".8" fill="currentColor" stroke="none"/></svg>'),
    ('X','https://x.com/velmastapp',ICON+'fill="currentColor"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>'),
]
SOC='<ul class="social">'+''.join(f'<li><a href="{u}" rel="me noopener" target="_blank" '+A('aria-label','soc'+n,f'Velmast on {n}',f'Velmast {n} hesabı',f'Velmast auf {n}')+f'>{i}</a></li>' for n,u,i in SOCIAL)+'</ul>'
S_SOON=('Phone and browser versions coming soon.','Telefon ve tarayıcı sürümleri yakında.','Handy- und Browserversion folgen bald.')
def btn(): return f'<div class="actions">{DLBTN}{GHBTN if SHOW_GITHUB else ""}</div>'+T('p','soonline',*S_SOON,' class="soonline"')
BTN=btn()
def shot(img,key,alt,h,title,extra=''):
    return (f'<figure class="win {extra}"><div class="bar"><i></i><i></i><i></i>'+T('span','bar_'+key,*title)+
            f'</div><a class="zoom" href="img/{img}"><img src="img/{img}" width="1600" height="{h}" loading="lazy" '+A('alt','alt_'+key,*alt)+'></a></figure>')
def feat(key,h,p,fig,flip=''):
    return f'<section class="feat {flip}" id="p-{key}"><div class="txt">'+T('h3','h_'+key,*h)+T('p','p_'+key,*p)+f'</div>{fig}</section>'
feats=''.join([
 feat('chart',('Write on the chart, test right away','Grafikte yaz, hemen dene','Im Chart schreiben, sofort testen'),
  ('Open a symbol and add indicators. Pick a ready-made strategy or write your own code; the result comes after costs, next to buy &amp; hold.',
   'Sembolü aç, göstergeleri ekle. Hazır bir strateji seç ya da kendi kodunu yaz; sonuç maliyetler düşülmüş olarak al-tut ile yan yana gelir.',
   'Symbol öffnen, Indikatoren hinzufügen. Eine fertige Strategie wählen oder eigenen Code schreiben; das Ergebnis erscheint nach Kosten neben Kaufen und Halten.'),
  shot('grafik.jpg','chart',('Apple daily candlestick chart with strategy code, test result and watchlist','Apple günlük mum grafiği, strateji kodu, test sonucu ve izleme listesi','Apple-Tageskerzen mit Strategiecode, Testergebnis und Beobachtungsliste'),1000,('Chart','Grafik','Chart'))),
 feat('luck',('It does not hide bad results','Kötü sonucu saklamaz','Schlechte Ergebnisse bleiben sichtbar'),
  ('All trials are counted together and every strategy gets a probability of being luck. Below, ready-made patterns on BIST 30 (Turkey): most are marked "Weak". Only the ones that pass go on to a locked final test.',
   'Bütün denemeler birlikte sayılır ve her stratejiye bir şans olasılığı verilir. Aşağıda BIST 30 üzerinde hazır kalıplar: çoğu "Zayıf". Yalnız geçenler kilitli son teste gider.',
   'Alle Versuche werden zusammen gezählt, und jede Strategie erhält eine Zufallswahrscheinlichkeit. Unten fertige Muster auf dem BIST 30 (Türkei): die meisten sind „Schwach“. Nur was besteht, kommt in einen gesperrten Abschlusstest.'),
  shot('sans-testi.jpg','luck',('Result table of ready-made strategies on BIST 30, most marked Weak','BIST 30 hazır strateji sonuç tablosu, çoğu Zayıf','Ergebnistabelle fertiger Strategien auf dem BIST 30, meist Schwach'),727,('Strategy workshop · Backtest','Strateji atölyesi · Geriye dönük test','Strategiewerkstatt · Backtest')),'flip'),
 feat('scan',('Write a condition, find the stocks','Bir koşul yaz, hisseleri bul','Bedingung schreiben, Aktien finden'),
  ('Describe it as a formula or in plain words and see which stocks in an index meet it.',
   'Formülle ya da düz yazıyla tarif et; endeksteki hangi hisselerin koşulu sağladığını gör.',
   'Als Formel oder in Worten beschreiben und sehen, welche Aktien eines Index sie erfüllen.'),
  shot('tarayici.jpg','scan',('BIST 30 stocks above their 200-day average','200 günlük ortalamanın üstündeki BIST 30 hisseleri','BIST-30-Aktien über ihrem 200-Tage-Durchschnitt'),722,('Screener','Tarayıcı','Screener'))),
 feat('market',('The whole market at a glance','Piyasanın tamamı tek bakışta','Der ganze Markt auf einen Blick'),
  ('Indices, policy rates and stock moves by sector.','Endeksler, politika faizleri ve sektörlere göre hisse hareketleri.','Indizes, Leitzinsen und Aktienbewegungen nach Sektoren.'),
  '<div class="stack">'+shot('isi-haritasi.jpg','heat',('BIST 30 heatmap by sector','BIST 30 ısı haritası','BIST-30-Heatmap nach Sektoren'),1000,('Heatmap','Isı haritası','Heatmap'))+
  shot('piyasa.jpg','rates',('Table of policy rates and index returns','Politika faizleri ve endeks getirileri tablosu','Tabelle mit Leitzinsen und Indexrenditen'),1000,('Market summary','Piyasa özeti','Marktzusammenfassung'))+'</div>','flip'),
])
PTABS='<div class="ptabs" id="ptabs" role="tablist" aria-label="What is inside" hidden>'+''.join(
 T('button','pt_'+k,*n,f' type="button" role="tab" id="pt-{k}" aria-controls="p-{k}" aria-selected="false"') for k,n in (
 ('chart',('Chart','Grafik','Chart')),('luck',('Luck check','Şans testi','Zufallstest')),('scan',('Screener','Tarayıcı','Screener')),('market',('Market','Piyasa','Markt'))))+'</div>'
HOW=[
 (('Look','Bak','Ansehen'),('Open a symbol, draw on the chart, add indicators.','Bir sembol aç, grafiğe çiz, gösterge ekle.','Symbol öffnen, im Chart zeichnen, Indikatoren hinzufügen.')),
 (('Write the rule','Kuralı yaz','Regel schreiben'),('Say when to buy and sell: ready-made strategy, rule builder or Python code.','Ne zaman alınıp satılacağını söyle: hazır strateji, kural kurucu ya da Python kodu.','Festlegen, wann gekauft und verkauft wird: fertige Strategie, Regelbaukasten oder Python-Code.')),
 (('Test it','Sına','Testen'),('See what it would have done on past prices, after costs, next to buy &amp; hold.','Geçmiş fiyatlarda ne yapacağını, maliyet düşülmüş ve al-tut ile yan yana gör.','Sehen, was sie auf alten Kursen gebracht hätte: nach Kosten, neben Kaufen und Halten.')),
 (('Doubt it','Şüphe et','Anzweifeln'),('Check luck, other symbols, nearby settings and a locked final period.','Şansı, başka sembolleri, yakın ayarları ve kilitli son dönemi denetle.','Zufall, andere Symbole, ähnliche Einstellungen und einen gesperrten Endzeitraum prüfen.')),
]
ALL=[
 (('Chart','Grafik','Chart'),[
  ('<strong>Timeframes</strong> from 1 hour to 1 month.','1 saatten 1 aya <strong>zaman dilimleri</strong>.','<strong>Zeitrahmen</strong> von 1 Stunde bis 1 Monat.'),
  ('<strong>Drawing tools</strong>: lines, levels, ruler, text.','<strong>Çizim araçları</strong>: çizgi, seviye, cetvel, yazı.','<strong>Zeichenwerkzeuge</strong>: Linien, Niveaus, Lineal, Text.'),
  ('<strong>Indicators</strong>, including market breadth and ones you write yourself.','Piyasa genişliği ve kendi yazdıkların dahil <strong>göstergeler</strong>.','<strong>Indikatoren</strong>, auch Marktbreite und selbst geschriebene.'),
  ('<strong>Alerts</strong> and your own watchlists.','<strong>Alarmlar</strong> ve kendi izleme listelerin.','<strong>Alarme</strong> und eigene Beobachtungslisten.')]),
 (('Strategy test','Strateji testi','Strategietest'),[
  ('<strong>Orders</strong>: stop loss, take profit, trailing stop, limit entry.','<strong>Emirler</strong>: zarar kes, kâr al, takip eden stop, limitli giriş.','<strong>Orders</strong>: Stop-Loss, Take-Profit, Trailing-Stop, Limit-Einstieg.'),
  ('<strong>Costs</strong> are subtracted; idle cash can earn interest.','<strong>Maliyet</strong> düşülür; boştaki para faiz kazanabilir.','<strong>Kosten</strong> werden abgezogen; freies Geld kann Zinsen bringen.'),
  ('<strong>Measures</strong>: Sharpe, Sortino, profit factor, worst drop, best and worst point of each trade.','<strong>Ölçüler</strong>: Sharpe, Sortino, kâr faktörü, en büyük düşüş, işlemlerin en iyi ve en kötü noktası.','<strong>Kennzahlen</strong>: Sharpe, Sortino, Profitfaktor, größter Verlust, bester und schlechtester Punkt je Trade.'),
  ('<strong>Batch test</strong>: the same rule on every stock in a list.','<strong>Toplu test</strong>: aynı kural listedeki her hissede.','<strong>Serientest</strong>: dieselbe Regel für jede Aktie einer Liste.')]),
 (('Strategy workshop','Strateji atölyesi','Strategiewerkstatt'),[
  ('<strong>Backtest</strong> many ideas at once, with a probability of luck.','Birçok fikri birden <strong>geriye dönük test</strong> et; her birine şans olasılığı.','Viele Ideen auf einmal im <strong>Backtest</strong>, mit Zufallswahrscheinlichkeit.'),
  ('<strong>Parameter search</strong> and <strong>cross test</strong> on other markets.','<strong>Parametre arama</strong> ve başka piyasalarda <strong>çapraz test</strong>.','<strong>Parametersuche</strong> und <strong>Kreuztest</strong> in anderen Märkten.'),
  ('<strong>Strategy mix</strong>: several strategies sharing one account.','<strong>Strateji karması</strong>: birkaç strateji tek hesapta.','<strong>Strategiemix</strong>: mehrere Strategien auf einem Konto.'),
  ('<strong>Paper tracking</strong> from today onward, with no real money.','Bugünden itibaren <strong>sanal takip</strong>, gerçek para yok.','<strong>Virtuelles Tracking</strong> ab heute, ohne echtes Geld.'),
  ('Optional: <strong>AI writes strategy ideas</strong> (needs your own Gemini key).','İsteğe bağlı: <strong>yapay zekâ strateji fikri yazar</strong> (kendi Gemini anahtarınla).','Optional: <strong>KI schreibt Strategieideen</strong> (mit eigenem Gemini-Schlüssel).')]),
 (('Screening and financials','Tarama ve finansallar','Screening und Finanzdaten'),[
  ('<strong>Screener</strong>: write a condition, get the matching stocks.','<strong>Tarayıcı</strong>: koşulu yaz, uyan hisseleri al.','<strong>Screener</strong>: Bedingung schreiben, passende Aktien erhalten.'),
  ('<strong>Financial statements and ratios</strong> of companies.','Şirketlerin <strong>finansal tabloları ve oranları</strong>.','<strong>Abschlüsse und Kennzahlen</strong> der Unternehmen.'),
  ('<strong>Cheap or expensive?</strong> Compared with its own past and its sector.','<strong>Ucuz mu pahalı mı?</strong> Kendi geçmişi ve sektörüyle karşılaştırma.','<strong>Günstig oder teuer?</strong> Vergleich mit eigener Historie und Sektor.'),
  ('<strong>Factor tests</strong>: rank stocks by a ratio and test that choice.','<strong>Faktör testleri</strong>: hisseleri orana göre sırala, seçimi sına.','<strong>Faktortests</strong>: Aktien nach Kennzahl ordnen und die Auswahl testen.')]),
 (('Market view','Piyasa bakışı','Marktübersicht'),[
  ('<strong>Overview</strong>: indices, currencies, commodities, policy rates.','<strong>Genel bakış</strong>: endeksler, döviz, emtia, politika faizleri.','<strong>Überblick</strong>: Indizes, Währungen, Rohstoffe, Leitzinsen.'),
  ('<strong>Heatmap</strong> and <strong>sector explorer</strong> by country.','Ülkeye göre <strong>ısı haritası</strong> ve <strong>sektör gezgini</strong>.','<strong>Heatmap</strong> und <strong>Sektorexplorer</strong> nach Land.'),
  ('<strong>Data health</strong>: shows missing days and stale prices.','<strong>Veri sağlığı</strong>: eksik günleri ve eski fiyatları gösterir.','<strong>Datenqualität</strong>: zeigt fehlende Tage und veraltete Kurse.')]),
 (('News and data','Haberler ve veri','Nachrichten und Daten'),[
  ('<strong>Events</strong>: 70+ wars, crises and elections, and what markets did next.','<strong>Olaylar</strong>: 70+ savaş, kriz, seçim ve sonrasında piyasalar.','<strong>Ereignisse</strong>: über 70 Kriege, Krisen, Wahlen und was die Märkte danach taten.'),
  ('<strong>Economic calendar</strong>: rate decisions, inflation, jobs.','<strong>Ekonomik takvim</strong>: faiz kararları, enflasyon, istihdam.','<strong>Wirtschaftskalender</strong>: Zinsentscheide, Inflation, Arbeitsmarkt.'),
  ('<strong>Headlines</strong> from central banks and company filings, plus a news archive.','Merkez bankası ve şirket bildirimlerinden <strong>başlıklar</strong> ve haber arşivi.','<strong>Schlagzeilen</strong> aus Zentralbank- und Firmenmeldungen, dazu ein Nachrichtenarchiv.'),
  ('<strong>Stocks</strong> from Turkey, the US, Germany, the UK and Japan.','Türkiye, ABD, Almanya, İngiltere ve Japonya <strong>hisseleri</strong>.','<strong>Aktien</strong> aus der Türkei, den USA, Deutschland, Großbritannien und Japan.'),
  ('<strong>Also</strong> indices, currencies, commodities, bond yields and crypto.','<strong>Ayrıca</strong> endeks, döviz, emtia, tahvil getirisi ve kripto.','<strong>Außerdem</strong> Indizes, Währungen, Rohstoffe, Anleiherenditen und Krypto.')]),
]
HOWH=''.join(f'<li><strong {t(f"how{i}",*h)}>{h[0]}</strong>'+T('span',f'howp{i}',*p)+'</li>' for i,(h,p) in enumerate(HOW))
EVENTS=[
 ('gfc','+13.2%','+%13,2','+13,2 %','up','2008',('Global financial crisis','Küresel finans krizi','Globale Finanzkrise'),('Gold','Altın','Gold')),
 ('tariff','-12.2%','-%12,2','-12,2 %','down','2025',('US tariffs on almost all countries','ABD\'nin neredeyse herkese gümrük vergisi','US-Zölle auf fast alle Länder'),('DAX','DAX','DAX')),
 ('gaza','+8.4%','+%8,4','+8,4 %','up','2025',('Gaza ceasefire','Gazze ateşkesi','Waffenruhe in Gaza'),('Gold','Altın','Gold')),
 ('iran','+27.9%','+%27,9','+27,9 %','up','2026',('Iran war','İran savaşı','Iran-Krieg'),('Brent crude','Brent petrol','Brent-Öl')),
 ('truce','-13.3%','-%13,3','-13,3 %','down','2026',('Ceasefire in the Iran war','İran savaşında ateşkes','Waffenruhe im Iran-Krieg'),('Brent crude','Brent petrol','Brent-Öl'))]
def num(e): return T('b','evv_'+e[0],e[1],e[2],e[3],f' class="{e[4]}"')
def what(e): return T('span','evm_'+e[0],e[7][0]+', one week later',e[7][1]+', bir hafta sonra',e[7][2]+', eine Woche danach')
STRIP=''.join('<span>'+T('span','evn_'+e[0],*e[6])+' · '+T('span','evw_'+e[0],*e[7])+' '+num(e)+'</span>' for e in EVENTS)
MARKS=''.join(f'<button type="button" data-i="{i}" aria-pressed="{str(i==3).lower()}"><b>{e[5]}</b>'+T('span','evn_'+e[0],*e[6])+'</button>' for i,e in enumerate(EVENTS))
READS=''.join(f'<div class="readout"{"" if i==3 else " hidden"}>'+T('strong','evv_'+e[0],e[1],e[2],e[3],f' class="{e[4]}"')+T('span','evn_'+e[0],*e[6],' class="what"')+what(e)+'</div>' for i,e in enumerate(EVENTS))
ICONS=['<path d="M4 18l5-6 4 3 7-9"/><path d="M4 4v16h16"/>','<path d="M9 3v6L4 19a1.5 1.5 0 0 0 1.4 2h13.2a1.5 1.5 0 0 0 1.4-2L15 9V3"/><path d="M8 3h8M7 15h10"/>','<circle cx="12" cy="12" r="3"/><path d="M12 3v3m0 12v3M3 12h3m12 0h3M6 6l2 2m8 8 2 2m0-12-2 2m-8 8-2 2"/>','<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>','<rect x="4" y="4" width="7" height="9"/><rect x="13" y="4" width="7" height="5"/><rect x="13" y="11" width="7" height="9"/><rect x="4" y="15" width="7" height="5"/>','<path d="M5 5h14v14H5z"/><path d="M8 9h8M8 12h8M8 15h5"/>']
ALLH=''.join('<section class="card"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+ICONS[i]+'</svg>'+T('h3',f'all{i}',*h)+'<ul>'+''.join(T('li',f'all{i}_{j}',*x) for j,x in enumerate(items))+'</ul></section>' for i,(h,items) in enumerate(ALL))
LIMITS=''.join(T('li',f'lim{i}',*m) for i,m in enumerate([
 ('No promise of returns. <strong>Most ideas fail the luck test</strong>, and passing it guarantees nothing.',
  'Getiri vaadi yok. <strong>Fikirlerin çoğu şans testini geçemez</strong>; geçmek de garanti değildir.',
  'Kein Renditeversprechen. <strong>Die meisten Ideen bestehen den Zufallstest nicht</strong>, und Bestehen garantiert nichts.'),
 ('It gives no buy or sell advice and sends no orders.','Alım-satım tavsiyesi vermez, emir göndermez.','Keine Kauf- oder Verkaufsempfehlungen, keine Orders.'),
 ('Past results do not show the future.','Geçmişteki sonuç geleceği göstermez.','Vergangene Ergebnisse sagen nichts über die Zukunft.'),
 ('Data is delayed and may be wrong or incomplete. For personal use.','Veriler gecikmeli, hatalı ya da eksik olabilir. Kişisel kullanım içindir.','Die Daten sind verzögert und können falsch oder unvollständig sein. Nur zur privaten Nutzung.'),
 ('The program is still in testing; if you see a bug, tell the person who sent you here.','Program deneme aşamasında; hata görürsen sana gönderen kişiye yaz.','Das Programm ist noch in der Testphase; melde Fehler der Person, die dich eingeladen hat.')]))
INSTALL=''.join(T('li',f'ins{i}',*m) for i,m in enumerate([
 ('Get <code>Velmast.exe</code> with the download button.','İndirme düğmesiyle <code>Velmast.exe</code> dosyasını indir.','<code>Velmast.exe</code> über den Download-Knopf herunterladen.'),
 ('Double-click the file. Nothing else to install.','Dosyaya çift tıkla. Başka bir şey kurman gerekmez.','Datei doppelklicken. Sonst ist nichts zu installieren.'),
 ('If "Windows protected your PC" appears, choose <strong>More info</strong>, then <strong>Run anyway</strong>. It shows because the program is not signed.',
  '"Windows bilgisayarınızı korudu" çıkarsa <strong>Ek bilgi</strong>, sonra <strong>Yine de çalıştır</strong>. Program imzalı olmadığı için çıkar.',
  'Erscheint „Der Computer wurde durch Windows geschützt“, <strong>Weitere Informationen</strong> und dann <strong>Trotzdem ausführen</strong> wählen. Grund: Das Programm ist nicht signiert.'),
 ('Later, open it from the <strong>Velmast</strong> shortcut on your desktop. New versions install themselves.',
  'Sonra masaüstündeki <strong>Velmast</strong> kısayolundan aç. Yeni sürümler kendiliğinden kurulur.',
  'Danach über die <strong>Velmast</strong>-Verknüpfung auf dem Desktop öffnen. Neue Versionen installieren sich selbst.')]))
MEMBER=''.join(T('li',f'mem{i}',*m) for i,m in enumerate([
 ('In the program: the gear at the top right, then <strong>Account</strong>, then <strong>Sign up</strong>.','Programda sağ üstteki dişli, sonra <strong>Hesap</strong>, sonra <strong>Üye ol</strong>.','Im Programm: Zahnrad oben rechts, dann <strong>Konto</strong>, dann <strong>Registrieren</strong>.'),
 ('Enter your e-mail and a password of at least 8 characters, then <strong>Create account</strong>. Keep the password: it cannot be reset by e-mail.',
  'E-posta ve en az 8 karakterlik şifre yaz, <strong>Hesap aç</strong>. Şifreni sakla: e-postayla yenilenemez.',
  'E-Mail und ein Passwort mit mindestens 8 Zeichen eingeben, dann <strong>Konto erstellen</strong>. Passwort gut aufbewahren: Zurücksetzen per E-Mail geht nicht.'),
 ('Send the approval code on screen to the person who sent you the program.','Ekrandaki onay kodunu programı sana gönderen kişiye ilet.','Den angezeigten Freigabecode an die Person schicken, die dir das Programm gegeben hat.'),
 ('After approval the data pack downloads.','Onaydan sonra veri paketi iner.','Nach der Freigabe wird das Datenpaket geladen.')]))
S['result']=('The best one got {n} of 120 days right.','En iyisi 120 günün {n} tanesini bildi.','Die beste hatte an {n} von 120 Tagen recht.')

import random
R=random.Random(7)
STARS='<svg class="stars" aria-hidden="true">'+''.join(f'<circle cx="{R.uniform(0,100):.1f}%" cy="{R.uniform(0,100):.1f}%" r="{R.choice((.7,1,1,1.4))}" fill="{R.choice(("#eef6f4","#eef6f4","#4fd1bf"))}" opacity=".5"/>' for _ in range(90))+'</svg>'
LANG=('<div class="lang" id="lang"><button type="button" id="lang-btn" aria-haspopup="menu" aria-expanded="false" aria-controls="lang-menu" aria-label="Language: English"><span id="lang-now">English</span></button>'
  '<div class="lang-menu" id="lang-menu" role="menu" aria-label="Language" hidden>'
  +''.join(f'<button type="button" role="menuitemradio" data-lang="{c}" lang="{c}" tabindex="-1" aria-checked="{str(c=="en").lower()}">{n}</button>' for c,n in (('en','English'),('tr','Türkçe'),('de','Deutsch')))
  +'</div></div>')
CSS+='  .history { text-align:center; padding:80px 0 0; }\n  .history .lead, .history .note { margin-left:auto; margin-right:auto; }\n  .history .win { margin:36px auto 0; max-width:62rem; text-align:left; }\n  .tabs { display:flex; justify-content:center; flex-wrap:wrap; gap:8px; margin:88px 0 0; scroll-margin-top:84px; }\n  .tabs button { font:700 1rem var(--body); color:var(--mist); background:transparent; border:1px solid var(--line); border-radius:999px; padding:10px 22px; cursor:pointer; transition:background .2s, color .2s, border-color .2s; }\n  .tabs button:hover { border-color:var(--sail); color:var(--foam); }\n  .tabs button[aria-selected="true"] { background:var(--sail); border-color:var(--sail); color:#032521; }\n  [role="tabpanel"] { scroll-margin-top:84px; padding-top:48px; }\n  [role="tabpanel"][hidden] { display:none; }\n  [role="tabpanel"] > h2:first-child, [role="tabpanel"] > .setup { margin-top:0; }\n'
CSS+='  /* Hareketler (26.12). Hepsi yalnız "hareketi azalt" kapalıyken; kapalıyken sayfa aynı, hareketsiz. */\n  .tabs { position:relative; }\n  .tabs button { position:relative; z-index:1; }\n  .pill { position:absolute; left:0; top:0; border-radius:999px; background:var(--sail); box-shadow:0 8px 26px rgba(79,209,191,.35); }\n  .tabs.sliding button[aria-selected="true"] { background:transparent; border-color:transparent; }\n  @media (prefers-reduced-motion:no-preference) {\n    @keyframes enter { from { opacity:0; transform:translateY(26px); filter:blur(6px); } }\n    @keyframes pop-up { from { opacity:0; transform:translateY(34px) scale(.95); } to { opacity:1; transform:none; } }\n    .hero h1 { animation:enter .9s cubic-bezier(.2,.7,.2,1) both; }\n    .hero .lead { animation:enter .9s .15s cubic-bezier(.2,.7,.2,1) both; }\n    .hero .actions { animation:enter .9s .3s cubic-bezier(.2,.7,.2,1) both; }\n    .pill { transition:transform .45s cubic-bezier(.3,1.3,.4,1), width .45s cubic-bezier(.3,1.3,.4,1), height .3s; }\n    .tabs button { transition:color .3s, border-color .3s, background-color .3s, background-size .35s; }\n    [role="tabpanel"]:not([hidden]) { animation:enter .55s cubic-bezier(.2,.7,.2,1) backwards; }\n    /* Programdaki düğmeler gibi: üzerine gelince ortadan dolar. */\n    .ghost, .tabs button[aria-selected="false"] { background-image:linear-gradient(rgba(79,209,191,.16),rgba(79,209,191,.16)); background-repeat:no-repeat; background-position:center; background-size:0 100%; }\n    .ghost { transition:transform .2s, border-color .2s, background-size .35s; }\n    .ghost:hover, .tabs button[aria-selected="false"]:hover { background-size:100% 100%; }\n    .primary svg { transition:transform .3s cubic-bezier(.3,1.6,.4,1); }\n    .primary:hover svg { transform:translateY(4px); }\n    .primary:active, .ghost:active, .tabs button:active, .again:active { transform:scale(.97); }\n    nav a { position:relative; }\n    nav .opt::after { content:""; position:absolute; left:0; right:0; bottom:-4px; height:2px; border-radius:2px; background:var(--sail); transform:scaleX(0); transition:transform .3s; }\n    nav .opt:hover::after { transform:scaleX(1); }\n    nav .brand img { transition:transform .5s cubic-bezier(.3,1.6,.4,1); }\n    nav .brand:hover img { transform:rotate(-12deg) scale(1.1); }\n    .social a { transition:transform .25s, color .2s, border-color .2s; }\n    .social a:hover { transform:translateY(-4px) rotate(-6deg); }\n    ::view-transition-old(root), ::view-transition-new(root) { animation-duration:.35s; }\n    @supports (animation-timeline:view()) {\n      .history > h2, .history > p { animation:pop-up linear both; animation-timeline:view(); animation-range:entry 0% entry 90%; }\n      .history > .win { animation:pop-up linear both; animation-timeline:view(); animation-range:entry 0% cover 34%; }\n      .honest li { animation:pop-up linear both; animation-timeline:view(); animation-range:entry 0% entry 100%; }\n      .all .card:nth-child(3n+2) { animation-range:entry 12% entry 92%; }\n      .all .card:nth-child(3n) { animation-range:entry 24% entry 100%; }\n      .how li:nth-child(2) { animation-range:entry 10% entry 90%; }\n      .how li:nth-child(3) { animation-range:entry 20% entry 95%; }\n      .how li:nth-child(4) { animation-range:entry 30% entry 100%; }\n    }\n  }\n'
CSS+='  /* Tasarım (27.12): yüzen cam menü, olay şeridi, tarih cetveli, numaralı bölümler, büyük kapanış. */\n  body { background-image:linear-gradient(rgba(159,189,186,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(159,189,186,.045) 1px,transparent 1px); background-size:64px 64px; }\n  nav.top { top:12px; max-width:74rem; margin:12px auto 0; width:calc(100% - 24px); padding:9px 12px 9px 20px; border:1px solid rgba(159,189,186,.18); border-radius:999px; background:rgba(7,26,31,.6); -webkit-backdrop-filter:blur(14px); backdrop-filter:blur(14px); }\n  nav.top.stuck { background:rgba(4,18,26,.86); }\n  h1 { font-size:clamp(2.6rem,7vw,5.8rem); letter-spacing:-.045em; max-width:20ch; }\n  .hero { padding-top:80px; margin-top:-70px; padding-top:150px; }\n  .stage { position:relative; }\n  .chip { position:absolute; z-index:2; text-align:left; padding:12px 18px; border:1px solid rgba(159,189,186,.28); border-radius:16px; background:rgba(9,32,39,.86); -webkit-backdrop-filter:blur(10px); backdrop-filter:blur(10px); box-shadow:0 18px 44px rgba(0,0,0,.5); font-size:.82rem; color:var(--mist); line-height:1.35; }\n  .chip b { display:block; font:800 1.7rem var(--display); color:var(--sail); }\n  .chip.bad b { color:var(--coral); }\n  .chip.one { left:-34px; top:120px; }\n  .chip.two { right:-30px; top:250px; }\n  .ticker { overflow:hidden; border-block:1px solid var(--line); background:var(--deep); padding:14px 0; -webkit-mask-image:linear-gradient(90deg,transparent,#000 8%,#000 92%,transparent); mask-image:linear-gradient(90deg,transparent,#000 8%,#000 92%,transparent); }\n  .ticker div { display:flex; width:max-content; }\n  .ticker span { display:flex; gap:10px; align-items:baseline; white-space:nowrap; padding-right:56px; color:var(--mist); font-size:.95rem; }\n  .ticker b { font:800 1.15rem var(--display); }\n  .up { color:var(--sail); } .down { color:var(--coral); }\n  .kicker { display:flex; align-items:center; justify-content:center; gap:14px; margin:0 0 16px; max-width:none; font-weight:700; font-size:.82rem; letter-spacing:.24em; text-transform:uppercase; color:var(--sail); }\n  .kicker::before, .kicker::after { content:""; width:46px; height:1px; background:linear-gradient(90deg,transparent,var(--sail)); }\n  .kicker::after { transform:scaleX(-1); }\n  .history h2 { font-size:clamp(2.3rem,6vw,4.6rem); letter-spacing:-.035em; }\n  .history { padding-top:110px; }\n  .ruler { margin:48px auto 0; max-width:62rem; border:1px solid var(--line); border-radius:24px; background:linear-gradient(165deg,#10343d,var(--deep) 62%); padding:34px 28px 18px; box-shadow:0 30px 70px rgba(0,0,0,.45); }\n  .readout { min-height:11.5rem; }\n  .readout strong { display:block; font:800 clamp(3.4rem,10vw,6.6rem)/1 var(--display); letter-spacing:-.04em; font-variant-numeric:tabular-nums; }\n  .readout span { display:block; color:var(--mist); margin-top:8px; }\n  .readout .what { color:var(--foam); font-weight:700; font-size:1.1rem; }\n  .marks { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); margin-top:26px; border-top:2px solid var(--line); background:repeating-linear-gradient(90deg,var(--line) 0 1px,transparent 1px 2%) top/100% 9px no-repeat; }\n  .marks button { position:relative; background:none; border:0; padding:24px 4px 8px; font:500 .85rem var(--body); color:var(--mist); cursor:pointer; line-height:1.3; }\n  .marks button::before { content:""; position:absolute; left:calc(50% - 8px); top:-9px; width:16px; height:16px; border-radius:50%; background:var(--deep); border:3px solid var(--mist); transition:transform .3s, background-color .3s, border-color .3s; }\n  .marks button b { display:block; font:800 1.1rem var(--display); color:var(--foam); }\n  .marks button:hover::before { border-color:var(--sail); transform:scale(1.2); }\n  .marks button[aria-pressed="true"] { color:var(--foam); }\n  .marks button[aria-pressed="true"]::before { background:var(--sail); border-color:var(--sail); transform:scale(1.35); box-shadow:0 0 0 7px rgba(79,209,191,.18); }\n  .luck { margin:110px auto 0; width:calc(100% - 24px); max-width:86rem; border:1px solid var(--line); border-radius:34px; }\n  .how { position:relative; gap:26px; }\n  .how li { position:relative; border-top:0; padding-top:74px; }\n  .how li::before { position:absolute; top:0; left:0; z-index:1; display:grid; place-items:center; width:52px; height:52px; border-radius:50%; border:1px solid var(--sail); background:var(--sea); font-size:1.3rem; }\n  .how li::after { content:""; position:absolute; left:52px; right:-26px; top:26px; height:1px; background:linear-gradient(90deg,var(--sail),var(--line)); }\n  .how li:last-child::after { right:0; }\n  .how + h2 { margin-top:96px; }\n  .all { grid-template-columns:repeat(6,minmax(0,1fr)); }\n  .all .card { grid-column:span 2; }\n  .all .card:nth-child(1), .all .card:nth-child(4) { grid-column:span 4; }\n  .all .card:nth-child(n+5) { grid-column:span 3; }\n  .all .card svg { width:42px; height:42px; padding:9px; margin-bottom:14px; border:1px solid var(--line); border-radius:12px; color:var(--sail); background:rgba(79,209,191,.08); }\n  .last { margin-top:110px; padding:80px 22px; border:1px solid var(--line); border-radius:34px; background:radial-gradient(90% 130% at 50% 0%,#1a6068,var(--deep) 70%); }\n  .last h2 { font-size:clamp(2.3rem,6vw,4.4rem); letter-spacing:-.035em; }\n  main { padding-bottom:40px; }\n  .wordmark { display:block; width:100%; margin-bottom:12px; font:800 clamp(3.6rem,17.5vw,15rem)/.95 var(--display); letter-spacing:-.05em; text-align:center; color:transparent; -webkit-text-stroke:1px rgba(159,189,186,.28); user-select:none; }\n  @media (max-width:1180px) { .chip.one { left:8px; } .chip.two { right:8px; } }\n  @media (max-width:980px) { .all { grid-template-columns:repeat(2,minmax(0,1fr)); } .all .card, .all .card:nth-child(n) { grid-column:span 1; } .how li::after { display:none; } }\n  @media (max-width:880px) { .chip { display:none; } .marks { grid-template-columns:minmax(0,1fr); border-top:0; background:none; margin-top:14px; } .marks button { text-align:left; padding:11px 4px 11px 34px; border-top:1px solid var(--line); } .marks button::before { left:4px; top:calc(50% - 8px); } .marks button b { display:inline; margin-right:10px; } .hero { padding-top:120px; } .ruler { padding:26px 18px 8px; } .last { padding:52px 18px; } }\n  @media (max-width:640px) { .all { grid-template-columns:minmax(0,1fr); } }\n  @media (prefers-reduced-motion:no-preference) {\n    .ticker div { animation:run 46s linear infinite; }\n    .ticker:hover div { animation-play-state:paused; }\n    @keyframes run { to { transform:translateX(-50%); } }\n    .chip { animation:enter .9s .9s backwards, bob 6s 2s ease-in-out infinite; }\n    .chip.two { animation-delay:1.15s, 3.5s; }\n    @keyframes bob { 50% { translate:0 -12px; } }\n    .readout > * { animation:enter .45s cubic-bezier(.2,.7,.2,1) backwards; }\n    .readout > :nth-child(2) { animation-delay:.06s; } .readout > :nth-child(3) { animation-delay:.12s; }\n  }\n'
# İmza görünümü ayrı dosyalarda: stil ve betik.
HERE=Path(__file__).resolve().parent
CSS+=(HERE/"signature.css").read_text(encoding="utf-8")
JS+=(HERE/"signature.js").read_text(encoding="utf-8")
page=f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Velmast</title>
<meta name="claude:search" content="Intro page for Velmast, a Windows app that tests investment ideas on past data; English, Turkish and German.">
<link rel="icon" href="logo.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,800&family=Instrument+Sans:wght@400;500;700&display=swap" rel="stylesheet">
<style>
{CSS}</style>
</head>
<body>
<div class="progress" aria-hidden="true"></div>
<nav class="wrap top"><span class="brand"><img src="logo.svg" alt="">Velmast</span>
    {T('a','navh','History','Tarih','Geschichte',' class="opt" href="#history"')}{T('a','navf','Features','Özellikler','Funktionen',' class="opt" href="#features"')}{T('a','navs','Setup','Kurulum','Einrichtung',' class="opt" href="#setup"')}{T('a','navd','Download','İndir','Laden',' class="navdl" href="/download"')}{NAV}{LANG}</nav>
<div class="hero">
  <div class="field" aria-hidden="true"><i></i><i></i></div>
  {STARS}
  <div class="wrap">
    {T('h1','h1','Does your idea work, <br><em>or is it luck?</em>','Fikrin işe yarıyor mu, <br><em>yoksa şans mı?</em>','Funktioniert deine Idee <br><em>oder ist es Glück?</em>')}
    {T('p','lead','Velmast tests your investment strategy on past prices, subtracts costs, compares it with buy &amp; hold and tells you how likely the result is just luck.',
       'Velmast yatırım stratejini geçmiş fiyatlarda dener, maliyeti düşer, al-tut ile karşılaştırır ve sonucun şans olma olasılığını söyler.',
       'Velmast testet deine Anlagestrategie an vergangenen Kursen, zieht Kosten ab, vergleicht sie mit Kaufen und Halten und sagt, wie wahrscheinlich das Ergebnis nur Zufall ist.',' class="lead"')}
    {BTN}
    <div class="stage">
    <div class="chip one bad">{T('span','c1a','Moving average rule, BIST 30','Ortalama kesişimi, BIST 30','Durchschnittsregel, BIST 30')}<b>97%</b>{T('span','c1b','chance it was luck','şans olma olasılığı','Zufallswahrscheinlichkeit')}</div>
    <div class="chip two">{T('span','c2a','Iran war, one week later','İran savaşı, bir hafta sonra','Iran-Krieg, eine Woche danach')}<b>{T('span','evv_iran','+27.9%','+%27,9','+27,9 %')}</b>{T('span','c2b','Brent crude','Brent petrol','Brent-Öl')}</div>
    {shot('grafik.jpg','hero',('Velmast main screen: candlestick chart, strategy code and watchlist','Velmast ana ekranı: mum grafiği, strateji kodu ve izleme listesi','Velmast-Hauptbildschirm: Kerzenchart, Strategiecode und Beobachtungsliste'),1000,('Main screen','Ana ekran','Hauptbildschirm')).replace(' loading="lazy"','')}
    </div>
  </div>
  <svg class="waves" viewBox="0 0 1200 90" preserveAspectRatio="none" aria-hidden="true"><path class="w w2" fill="#0f3a40" d="M-400 40q100-34 200 0t200 0 t200 0 t200 0 t200 0 t200 0 t200 0 t200 0 t200 0V90H-400z"/><path class="w" fill="#04121a" d="M-400 56q100-30 200 0t200 0 t200 0 t200 0 t200 0 t200 0 t200 0 t200 0 t200 0V90H-400z"/></svg>
</div>
<div class="ticker" aria-hidden="true"><div>{STRIP}{STRIP}</div></div>
<main class="wrap">
  <section class="history" id="history">
    {T('p','k1','History','Tarih','Geschichte',' class="kicker"')}
    {T('h2','evh','And what did history do?','Peki tarihte ne oldu?','Und was geschah in der Geschichte?')}
    {T('p','evp','More than 70 wars, crises and elections on one timeline. Open one and see what gold, oil and stock indices did next.',
       'Tek zaman çizgisinde 70\'ten fazla savaş, kriz ve seçim. Birini aç; altın, petrol ve endeksler sonra ne yapmış gör.',
       'Über 70 Kriege, Krisen und Wahlen auf einer Zeitleiste. Eines öffnen und sehen, was Gold, Öl und Aktienindizes danach taten.',' class="lead"')}
    <div class="ruler">
      <div aria-live="polite">{READS}</div>
      <div class="marks">{MARKS}</div>
    </div>
    {shot('olaylar.jpg','events',('Event page for the 2008 financial crisis: how long it lasted and what markets did','2008 finans krizinin olay sayfası: ne kadar sürdü, piyasalar ne yaptı','Ereignisseite zur Finanzkrise 2008: Dauer und Verhalten der Märkte'),980,('Events','Olaylar','Ereignisse'))}
    {T('p','evn','It shows what happened after an event, not proof of what caused it.','Olaydan sonra ne olduğunu gösterir; neyin neden olduğunu kanıtlamaz.','Es zeigt, was nach einem Ereignis geschah, und beweist nicht die Ursache.',' class="note"')}
  </section>
</main>
<div class="luck">
  <div class="wrap luck-grid">
    <div>
      <span class="coin" id="coin" aria-hidden="true"></span>
      {T('h2','coinh','200 coin tosses','200 kere yazı tura','200 Münzwürfe')}
      {T('p','coinp','Each line is a "strategy" that says buy or sell at random every day. None of them knows anything. The best one still looks very successful.',
         'Her çizgi, her gün rastgele al ya da sat diyen bir "strateji". Hiçbirinde bilgi yok. Yine de en iyisi çok başarılı görünür.',
         'Jede Linie ist eine „Strategie“, die jeden Tag zufällig Kaufen oder Verkaufen sagt. Keine weiß etwas. Trotzdem sieht die beste sehr erfolgreich aus.')}
      <p class="result" id="result" aria-live="polite"></p>
      {T('p','coinn','That is why Velmast counts trials together. This drawing is a simulation with random numbers, not real market data.',
         'Velmast denemeleri bu yüzden birlikte sayar. Bu çizim rastgele sayılarla yapılan bir canlandırmadır, gerçek piyasa verisi değildir.',
         'Deshalb zählt Velmast alle Versuche zusammen. Die Zeichnung ist eine Simulation mit Zufallszahlen, keine echten Marktdaten.',' class="small"')}
      {T('button','again','Toss again','Yeniden at','Neu werfen',' type="button" class="again" id="again"')}
    </div>
    <canvas id="paths" role="img" {A('aria-label','canvas','200 random curves; the highest one is marked','200 rastgele eğri; en yükseğe çıkan vurgulanmış','200 Zufallskurven; die höchste ist hervorgehoben')}></canvas>
  </div>
</div>
<main class="wrap">
  <div class="tabs" id="tabs" role="tablist" {A('aria-label','tabs','Details','Ayrıntılar','Details')}>
    {T('button','tab1','How it works','Nasıl çalışır','So funktioniert es',' type="button" role="tab" id="tab-features" aria-controls="features" aria-selected="true"')}
    {T('button','tab2','Everything inside','Neler var','Alles drin',' type="button" role="tab" id="tab-allsec" aria-controls="allsec" aria-selected="false" tabindex="-1"')}
    {T('button','tab3','Install','Kurulum','Installation',' type="button" role="tab" id="tab-setup" aria-controls="setup" aria-selected="false" tabindex="-1"')}
  </div>
  <div class="features" role="tabpanel" id="features" aria-labelledby="tab-features">
    {T('h2','howh','How it works','Nasıl çalışır','So funktioniert es')}
    <ol class="how">{HOWH}</ol>
    {T('h2','feath','What is inside','Programda neler var','Was drin ist')}
    <div class="products">{PTABS}{feats}</div>
    {T('p','shots','Screenshots are from December 2026 versions (English interface). Click to enlarge. Historical examples, not current prices or advice.',
       'Ekran görüntüleri Aralık 2026 sürümlerinden (İngilizce arayüz). Büyütmek için tıkla. Tarihsel örnektir, güncel fiyat ya da öneri değildir.',
       'Screenshots aus Versionen vom Dezember 2026 (englische Oberfläche). Zum Vergrößern klicken. Historische Beispiele, keine aktuellen Kurse oder Empfehlungen.',' class="small"')}
  </div>
  <div role="tabpanel" id="allsec" aria-labelledby="tab-allsec">
    {T('h2','allh','Everything in Velmast','Velmast\'ta neler var','Alles in Velmast',' class="sub"')}
    <div class="all">{ALLH}</div>
  </div>
  <div role="tabpanel" id="setup" aria-labelledby="tab-setup">
  <div class="setup">
    <section class="card">
      {T('h3','insh','Install (Windows)','Kurulum (Windows)','Installation (Windows)')}
      <ol>{INSTALL}</ol>
      {T('p','mac','There is no ready package for Mac and Linux yet.','Mac ve Linux için hazır paket henüz yok.','Für Mac und Linux gibt es noch kein fertiges Paket.',' class="small"')}
    </section>
    <section class="card">
      {T('h3','memh','Account (optional)','Üyelik (isteğe bağlı)','Konto (optional)')}
      {T('p','memp','The program also works without an account. With one, your settings sync; after approval the ready data pack and news archive download.',
         'Program hesapsız da çalışır. Hesapla ayarların eşitlenir; onaydan sonra hazır veri paketi ve haber arşivi iner.',
         'Das Programm läuft auch ohne Konto. Mit Konto werden die Einstellungen synchronisiert; nach der Freigabe werden Datenpaket und Nachrichtenarchiv geladen.',' class="small"')}
      <ol>{MEMBER}</ol>
      {T('p','memn','Your e-mail address and synced data are kept on a server in Frankfurt; deleting your account deletes them too.',
         "E-posta adresin ve eşitlenen verilerin Frankfurt'taki sunucuda tutulur; hesabını silince onlar da silinir.",
         'E-Mail-Adresse und synchronisierte Daten liegen auf einem Server in Frankfurt; beim Löschen des Kontos werden sie mitgelöscht.',' class="small"')}
    </section>
  </div>
  </div>
  <section class="honest">
    {T('h2','limh','What it does not promise','Ne vaat etmiyor','Was es nicht verspricht')}
    <ul>{LIMITS}</ul>
  </section>
  <section class="last">
    {T('p','k3','Your turn','Sıra sende','Du bist dran',' class="kicker"')}
    {T('h2','lasth','Start testing your idea','Fikrini sınamaya başla','Teste deine Idee')}
    {BTN}
  </section>
</main>
<footer><div class="wrap"><span class="wordmark" aria-hidden="true">Velmast</span>{T('span','foot','Velmast. Not investment advice.','Velmast. Yatırım tavsiyesi değildir.','Velmast. Keine Anlageberatung.')}{FOOT}{SOC}</div></footer>
<dialog id="box"><img id="big" alt=""></dialog>
<script>
  const I18N = {{ en: {{ result: {json.dumps(S['result'][0])} }}, tr: {json.dumps({k:v[1] for k,v in S.items()},ensure_ascii=False)}, de: {json.dumps({k:v[2] for k,v in S.items()},ensure_ascii=False)} }};
{JS}</script>
</body>
</html>
"""
import hashlib,re
page=re.sub(r'img/[\w-]+\.jpg',lambda m:m[0]+'?v='+hashlib.sha256((OUT/m[0]).read_bytes()).hexdigest()[:8],page)
(OUT/'index.html').write_text(page,encoding='utf-8')
lines=([f"/github {GH} 302"] if SHOW_GITHUB else [])
r=OUT/'_redirects'
r.write_text('\n'.join(lines)+'\n',encoding='utf-8') if lines else r.unlink(missing_ok=True)

# İndirme aktarıcısı (Cloudflare Pages işlevi, yol: /download). site/ dışında durur: ziyaretçiye dosya olarak sunulmaz.
# Yönlendirme yapmaz; dosyayı kendi üzerinden akıtır, böylece tarayıcıda GitHub adresi görünmez. Hep son sürümü alır.
FN=OUT.parent/'functions'; FN.mkdir(exist_ok=True)
(FN/'download.js').write_text("""const SOURCE = '%s';

export async function onRequest({ request }) {
  if (request.method !== 'GET' && request.method !== 'HEAD') return new Response(null, { status: 405, headers: { Allow: 'GET, HEAD' } });
  const range = request.headers.get('Range');
  // Yukarıya hep GET: imzalı adres HEAD isteğini reddeder.
  const source = await fetch(SOURCE, { headers: range ? { Range: range } : {}, redirect: 'follow' });
  if (!source.ok) {
    await source.body?.cancel();
    return new Response('The download is not available right now. Please try again in a few minutes.', { status: 502, headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow' } });
  }
  // Başlıklar sıfırdan: kaynağın hiçbir başlığı ziyaretçiye geçmez.
  const headers = new Headers({ 'Content-Type': 'application/octet-stream', 'Content-Disposition': 'attachment; filename="Velmast.exe"', 'Cache-Control': 'no-store', 'Accept-Ranges': 'bytes', 'X-Robots-Tag': 'noindex, nofollow' });
  for (const name of ['Content-Length', 'Content-Range']) if (source.headers.has(name)) headers.set(name, source.headers.get(name));
  if (request.method === 'HEAD') await source.body?.cancel();
  return new Response(request.method === 'HEAD' ? null : source.body, { status: source.status, headers });
}
""" % ADDRESS, encoding='utf-8')
