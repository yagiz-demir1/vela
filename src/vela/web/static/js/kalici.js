// Arayüz ayarlarının kalıcılığı (G-276, Yağız 11.12). Sayfadaki her şeyden önce, modül olmayan bir betik olarak
// çalışır: diğer betikler localStorage'ı okumadan önce eksik `vela.*` anahtarları bilgisayardaki dosyadan
// (`/api/arayuz-ayarlari`) doldurulur. Sonra her `vela.*` setItem/removeItem dosyaya da yazılır.
// Neden: Vela.exe'nin penceresi gizli moddaydı, localStorage her kapanışta siliniyordu.
// Kural: tarayıcıdaki değer önce gelir (en yeni odur); dosya sadece eksikleri doldurur. Yeni bir ayar için kod
// gerekmez: anahtar "vela." ile başlasın, değer metin olsun. localStorage.clear() dosyaya yansımaz.
(function () {
  const PREFIX = 'vela.';
  const URL = '/api/arayuz-ayarlari';
  let store;
  try { store = window.localStorage; } catch { return; }
  if (!store) return;
  let saved = null;
  try {
    const request = new XMLHttpRequest();
    request.open('GET', URL, false); // eşzamanlı: tema ve dil ilk çizimden önce okunur (bu bilgisayardaki sunucu)
    const language = store.getItem('vela.dil'); // G-215: English seçiliyse her istek dili bildirir (i18n.js)
    if (language && language !== 'tr') request.setRequestHeader('X-Vela-Dil', language);
    request.send();
    if (request.status === 200) saved = JSON.parse(request.responseText).ayarlar;
  } catch { /* sunucuya ulaşılamadı: sadece tarayıcı saklaması */ }
  if (!saved || typeof saved !== 'object') return;

  const proto = Storage.prototype;
  const setItem = proto.setItem;
  const removeItem = proto.removeItem;

  function snapshot() {
    const values = {};
    for (let i = 0; i < store.length; i += 1) {
      const key = store.key(i);
      if (key && key.startsWith(PREFIX)) values[key] = store.getItem(key);
    }
    return values;
  }

  for (const [key, value] of Object.entries(saved)) {
    if (key.startsWith(PREFIX) && typeof value === 'string' && store.getItem(key) === null) setItem.call(store, key, value);
  }

  // G-918: ilk açılışta (hiç `vela.*` ayarı yok) dil sistemin dilidir; desteklenmeyen dilde English. Ayarı olan eski
  // kullanıcının dili kendiliğinden değişmez. Türkçe zaten varsayılan (i18n.js DEFAULT_LANGUAGE), yazılmaz.
  if (Object.keys(snapshot()).length === 0) {
    const system = (navigator.languages || []).map((tag) => tag.slice(0, 2).toLowerCase());
    const language = system.find((code) => ['tr', 'en', 'de'].includes(code)) || 'en';
    if (language !== 'tr') setItem.call(store, 'vela.dil', language);
  }

  // Gönderim: aynı anda bir istek; o sürerken gelen değişiklikler bitince tek istekte gider.
  let sending = false;
  let dirty = false;
  function send() {
    if (sending) { dirty = true; return; }
    sending = true;
    dirty = false;
    fetch(URL, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ayarlar: snapshot() }) })
      .catch(() => { /* sunucu kapalı: tarayıcıda kalır, sonraki değişiklikte yeniden denenir */ })
      .finally(() => { sending = false; if (dirty) send(); });
  }

  function touches(storage, key) {
    return storage === store && String(key).startsWith(PREFIX);
  }
  proto.setItem = function (key, value) {
    setItem.call(this, key, value);
    if (touches(this, key)) send();
  };
  proto.removeItem = function (key) {
    removeItem.call(this, key);
    if (touches(this, key)) send();
  };
  window.addEventListener('pagehide', () => {
    if (!sending && !dirty) return;
    try {
      navigator.sendBeacon(URL, new Blob([JSON.stringify({ ayarlar: snapshot() })], { type: 'application/json' }));
    } catch { /* kapanıyor */ }
  });

  const now = snapshot();
  const same = Object.keys(now).length === Object.keys(saved).length
    && Object.entries(now).every(([key, value]) => saved[key] === value);
  if (!same) send(); // tarayıcıda dosyada olmayan (ya da farklı) ayar var: dosyayı güncelle
}());
