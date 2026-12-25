// Arayüz ayarlarının kalıcılığı (G-276, 11.12). Sayfadaki her şeyden önce, modül olmayan bir betik olarak
// çalışır: diğer betikler localStorage'ı okumadan önce eksik `vela.*` anahtarları bilgisayardaki dosyadan
// (`/api/arayuz-ayarlari`) doldurulur. Sonra her `vela.*` setItem/removeItem dosyaya da yazılır.
// Neden: Vela.exe'nin penceresi gizli moddaydı, localStorage her kapanışta siliniyordu.
// Kural (G-940): dosyaya henüz ulaşmamış değişiklikte (SENT_KEY'deki anahtarlar) tarayıcı, diğer her şeyde dosya
// geçerlidir; böylece başka pencerede ya da bilgisayarda değişen ayar eski değerle ezilmez. Tarayıcı ilk kez
// eşitleniyorsa ya da dosya boşsa tarayıcıdaki değer önce gelir, dosya sadece eksikleri doldurur. Yeni bir ayar için
// kod gerekmez: anahtar "vela." ile başlasın, değer metin olsun. localStorage.clear() dosyaya yansımaz.
(function () {
  const PREFIX = 'vela.';
  const SENT_KEY = 'vela-gonderilecek'; // [dosyaya henüz yazılmamış anahtarlar]; "vela." ile başlamaz, eşitlenmez
  const URL = '/api/arayuz-ayarlari';
  let store;
  try { store = window.localStorage; } catch { return; }
  if (!store) return;
  let saved = null;
  let box = null;
  let gate = null; // G-1315: sitenin kapısı bu sayfanın kutusunu böyle bildirir; masaüstünde yoktur
  try {
    const request = new XMLHttpRequest();
    request.open('GET', URL, false); // eşzamanlı: tema ve dil ilk çizimden önce okunur (bu bilgisayardaki sunucu)
    const language = store.getItem('vela.dil'); // G-215: English seçiliyse her istek dili bildirir (i18n.js)
    if (language && language !== 'tr') request.setRequestHeader('X-Vela-Dil', language);
    request.send();
    if (request.getResponseHeader('X-Site-Kapi') === 'giris') { location.replace('/kapi/giris'); return; }
    gate = request.getResponseHeader('X-Site-Kutu');
    if (request.status === 200) ({ ayarlar: saved, kutu: box = null } = JSON.parse(request.responseText));
  } catch { /* sunucuya ulaşılamadı: sadece tarayıcı saklaması */ }

  // G-1315: sayfa, açıldığı kutunun işaretini her istekte yollar. Aynı tarayıcıda sonradan başkası girdiyse kapı bu eski
  // sekmenin isteğini geri çevirir ve sayfa yenilenir; oturum bittiyse giriş sayfası açılır. İşaret öğrenilemediyse (ilk
  // istek düştü) ilk kaydetme de geri çevrilir ve sayfa yenilenip işareti alır.
  if (document.documentElement.dataset.kip === 'web') {
    const send = window.fetch.bind(window);
    // Çıkışın cevabı yoldayken 401 alan istek sayfayı değiştirmez: değiştirseydi tarayıcı o cevabı ("sakladıklarını sil") işlemezdi.
    let leaving = false;
    document.addEventListener('submit', (event) => { if (event.target.id === 'siteden-cikis') leaving = true; }, true);
    window.fetch = async (input, init = {}) => {
      const request = input instanceof Request ? input : null;
      if (new window.URL(request ? request.url : String(input), location.href).origin !== location.origin) return send(input, init);
      const headers = new Headers(init.headers || (request ? request.headers : undefined));
      if (gate) headers.set('X-Site-Kutu', gate);
      const response = await send(input, { ...init, headers });
      const order = response.headers.get('X-Site-Kapi');
      if (order && !leaving) { // birkaç istek birden geri çevrilir: ikinci yönlenme ilkini yarıda keserdi
        leaving = true;
        if (order === 'giris') location.replace('/kapi/giris'); else location.reload();
      }
      return response;
    };
  }

  const NEW_KEY = 'vela-yeni'; // eşitlenmez: ayar dosyası okunamayan ilk açılışta "yeni kullanıcı" unutulmasın
  if (!saved || typeof saved !== 'object') {
    const keys = Array.from({ length: store.length }, (_, i) => store.key(i));
    if (!keys.some((key) => key.startsWith(PREFIX))) try { store.setItem(NEW_KEY, '1'); } catch { /* saklama dolu */ }
    return;
  }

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

  function unsent() {
    try {
      const keys = JSON.parse(store.getItem(SENT_KEY));
      return Array.isArray(keys) ? keys : null;
    } catch { return null; }
  }
  function setUnsent(keys) {
    try { setItem.call(store, SENT_KEY, JSON.stringify([...new Set(keys)])); } catch { /* saklama dolu */ }
  }

  // G-1300: sitede herkes aynı adrestedir. Tarayıcıda başka birinin kutusundan kalan ayarlar bu kişinin değildir: atılır,
  // yoksa aşağıda bu kişinin dosyasına yazılırdı.
  const BOX_KEY = 'vela-kutu';
  if (box && store.getItem(BOX_KEY) !== box) {
    for (const key of Object.keys(snapshot())) removeItem.call(store, key);
    removeItem.call(store, SENT_KEY);
    try { setItem.call(store, BOX_KEY, box); } catch { /* saklama dolu */ }
  }
  // Saklama bütün sekmelerde ortaktır. Öbür sekmede başkası girdiyse bu eski sekme yazmaz, yenilenir: yazdığı değer yeni
  // kişinin gönderilmemiş ayarı sanılırdı.
  const owner = store.getItem(BOX_KEY);
  function takenOver() {
    if (!box || store.getItem(BOX_KEY) === owner) return false;
    location.reload();
    return true;
  }

  const waiting = Object.keys(saved).length ? unsent() : null; // null: tarayıcıdaki her değer önce gelir
  for (const [key, value] of Object.entries(saved)) {
    if (!key.startsWith(PREFIX) || typeof value !== 'string') continue;
    if (waiting ? !waiting.includes(key) : store.getItem(key) === null) setItem.call(store, key, value);
  }
  if (waiting) {
    for (const key of Object.keys(snapshot())) {
      if (!(key in saved) && !waiting.includes(key)) removeItem.call(store, key); // başka yerde silindi
    }
  }

  // G-1355: varsayılan dil English (sistemin diline bakılmaz). Hiç `vela.*` ayarı yoksa program ilk kez açılıyor; ayarı
  // olup dil seçmemiş kişi eskiden beri Türkçe kullanıyordur, habersiz değişmez. İkisinde de dil yazılır: yazılmazsa
  // yeni kullanıcı sonraki açılışta eski kullanıcı sanılırdı. Aynı kural: web/launcher_language.py.
  if (store.getItem('vela.dil') === null) {
    setItem.call(store, 'vela.dil', Object.keys(snapshot()).length && !store.getItem(NEW_KEY) ? 'tr' : 'en');
  }

  const changes = (keys) => Object.fromEntries(keys.map((key) => [key, store.getItem(key)])); // null: silindi
  const body = (values) => JSON.stringify({ degisen: values });

  // Gönderim: aynı anda bir istek; o sürerken gelen değişiklikler bitince tek istekte gider.
  let sending = false;
  let dirty = false;
  function send() {
    if (sending) { dirty = true; return; }
    sending = true;
    dirty = false;
    const values = changes(unsent() ?? []);
    const put = (text) => fetch(URL, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: text });
    put(body(values))
      .then(async (response) => { // dosya yok ya da bozuk: sadece değişeni yazmak öbür ayarları kaybettirirdi
        if (!response.ok || !(await response.json()).eksik) return response;
        return put(JSON.stringify({ ayarlar: snapshot() }));
      })
      .then((response) => { // gönderirken yeniden değişen anahtar beklemede kalır
        if (response.ok) setUnsent((unsent() ?? []).filter((key) => !(key in values) || store.getItem(key) !== values[key]));
      })
      .catch(() => { /* sunucu kapalı: tarayıcıda kalır, sonraki değişiklikte yeniden denenir */ })
      .finally(() => { sending = false; if (dirty) send(); });
  }

  function touches(storage, key) {
    return storage === store && String(key).startsWith(PREFIX);
  }
  proto.setItem = function (key, value) {
    if (touches(this, key) && takenOver()) return;
    setItem.call(this, key, value);
    if (touches(this, key)) { setUnsent([...(unsent() ?? []), String(key)]); send(); }
  };
  proto.removeItem = function (key) {
    if (touches(this, key) && takenOver()) return;
    removeItem.call(this, key);
    if (touches(this, key)) { setUnsent([...(unsent() ?? []), String(key)]); send(); }
  };
  window.addEventListener('pagehide', () => {
    const keys = unsent() ?? [];
    if (!keys.length) return;
    if (gate) { // sendBeacon başlık taşıyamaz; `keepalive` sayfa kapanırken de gider
      fetch(URL, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: body(changes(keys)), keepalive: true }).catch(() => {});
      return;
    }
    try {
      navigator.sendBeacon(URL, new Blob([body(changes(keys))], { type: 'application/json' }));
    } catch { /* kapanıyor */ }
  });

  // G-981: hesapla eşitlenen ayar başka bilgisayardan geldi. Burada bekleyen değişikliği olmayan anahtarlar dosyadaki
  // değeri alır; yoksa sonraki kayıt eski değerin üstüne yazılıp geleni ezerdi.
  window.velaAyarlariTazele = async (keys) => {
    const values = (await (await fetch(URL)).json()).ayarlar;
    if (!Object.keys(values).length) return; // dosya yok ya da okunamadı: tarayıcıdaki değerler silinmesin
    const waitingNow = unsent() ?? [];
    for (const key of keys) {
      if (!key.startsWith(PREFIX) || waitingNow.includes(key)) continue;
      if (typeof values[key] === 'string') setItem.call(store, key, values[key]);
      else removeItem.call(store, key);
    }
  };

  const now = snapshot();
  const different = [...new Set([...Object.keys(now), ...(waiting ?? [])])].filter((key) => now[key] !== saved[key]);
  setUnsent(different);
  if (different.length) send(); // tarayıcıda dosyada olmayan (ya da farklı) ayar var: dosyayı güncelle
}());
