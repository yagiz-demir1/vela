// İlk açılış rehberi (G-201): yeni kullanıcıya Vela'nın ne olduğu, veri, ilk strateji ve ilk test.
// G-275 (11.12): tarayıcı ve Strateji atölyesi de anlatılır (G-844: parametre adımı atölyedeki Parametre aramayı açar). Bu adımlar ilgili
// sayfayı açar (`page`); rehber kapanınca grafiğe dönülür. `target` bir öğe ya da öğe listesi döndürür.
// Bir kez görünür (bilgisayarda `veri/rehber.json`, G-275; tarayıcıda ayrıca localStorage "vela.rehber"); her adımda "Geç" ya da Escape ile kapanır; Ayarlar → Detaylar yeniden açar.
// Kart sayfayı kilitlemez: kullanıcı vurgulanan öğeyi kart açıkken deneyebilir.
// G-1140 (23.12): "Konu" listesi tanıtım turundan ayrı olarak her pencerenin anlatımına gider (guide-topics.js).
import { $, element } from './dom.js';
import { TOPIC_GROUPS, TOPICS } from './guide-topics.js';
import { currentPage, showPage } from './pages.js';

// G-1300: sitede bulunmayan masaüstü işleri orada anlatılmaz (`siteText`).
const stepText = (step) => (document.documentElement.dataset.kip === 'web' && step.siteText) || step.text;

const KEY = 'vela.rehber';

const STEPS = [
  {
    title: 'Velmast\'a hoş geldin',
    text: [
      'Velmast fikrini geçmiş veride, maliyetler dahil test eder ve al-tut\'la karşılaştırır. İşlem yapmaz; '
        + 'yatırım tavsiyesi değildir.',
      'Bu rehber bir fikri baştan sona test etmeyi adım adım gösterir. Çerçeveli öğeyi rehber açıkken deneyebilirsin.',
      'Her pencerenin anlatımı için yukarıdaki "Konu" listesini kullan.',
    ],
  },
  {
    title: 'Veri: bir sembol seç',
    text: [
      '1. Listeden bir sembole bas ya da üstteki "Sembol ara" kutusuna adını yaz.',
      '2. Grafik açılır. Fiyatlar ilk seçimde indirilir ve bilgisayarına kaydedilir.',
      '3. Verileri sonra güncellemek için: Ayarlar → Veri.',
    ],
    target: () => document.querySelector('.izleme'),
  },
  {
    title: 'İlk strateji: bir kural seç',
    text: [
      '1. Alttaki strateji panelinde "Hazır stratejiler" menüsünü aç ve bir strateji seç (ör. ortalama kesişimi).',
      '2. Açılan formda sayıları değiştir ve "Uygula"ya bas: kural editöre yazılır.',
      '3. Kod yazmak istemezsen "Kural kurucu…" ile göstergelerden giriş ve çıkış kuralı kur.',
    ],
    target: () => $('hazir-stratejiler'),
    before: () => { if ($('sekme-kod')?.getAttribute('aria-selected') !== 'true') $('sekme-kod')?.click(); },
  },
  {
    title: 'İlk test',
    text: [
      '1. "Test et"e bas: kural seçili sembolün geliştirme döneminde, işlem maliyetleriyle test edilir.',
      '2. Sonuç sekmesi açılır: getiri, en büyük düşüş ve al-tut farkı. Fark eksiyse kural bu dönemde sadece '
        + 'beklemekten geride kalmıştır.',
      '3. Kuralı "Kaydet" ile sakla. Raporda "Stratejiyi test et"e bas: ayrılmış final dönemi yalnız orada, bir kez açılır.',
    ],
    target: () => $('strateji-test-et'),
  },
  {
    title: 'Tarayıcı',
    text: [
      '1. Üstte Tarama sistemleri → Tarayıcı (rehber şimdi açtı).',
      '2. Listeyi seç, bir hazır taramaya bas: koşulu son günde sağlayan semboller hemen listelenir.',
      '3. Sayıları "Düzenle" ile değiştir ya da "+ Koşul" ile başka koşul ekle, sonra "Tara"ya bas.',
      '4. Bir satıra basınca o sembolün grafiği açılır; oradan stratejiyi o sembolde test edebilirsin.',
    ],
    target: () => $('tarama-kosul-ekle'),
    page: 'tarayici',
  },
  {
    title: 'Strateji atölyesi: sonuç geçmişi',
    text: [
      '1. Üstteki "Strateji atölyesi" düğmesi testlerin sonrasını toplar. İlk sayfa: Sonuç geçmişi.',
      '2. Her test (tek sembol, toplu test) buraya kendiliğinden kaydedilir.',
      '3. En az iki satırı işaretle ve "Karşılaştır"a bas: sonuçlar yan yana görünür.',
    ],
    target: () => $('sayfa-gecmis'),
    page: 'gecmis',
  },
  {
    title: 'Strateji atölyesi: geriye dönük test',
    text: [
      '1. "Kendi koşulların"da koşullarını kodsuz kur ya da "Kendi stratejini yaz"da kodunu yaz.',
      '2. Sembolü seç ve test et; her strateji aynı kurallarla al-tut\'la kıyaslanır.',
      '3. "Yapay zekayla": isteği kopyalayıp bağlı yapay zeka programına yapıştır. Bir kez bağlanır: Ayarlar → Entegrasyon.',
    ],
    siteText: [
      '1. "Kendi koşulların"da koşullarını kodsuz kur ya da "Kendi stratejini yaz"da kodunu yaz.',
      '2. Sembolü seç ve test et; her strateji aynı kurallarla al-tut\'la kıyaslanır.',
    ],
    target: () => $('sayfa-arastirma'),
    page: 'arastirma',
  },
  {
    // G-844 (19.12): grafik altındaki Tarama sekmesi kalktı; bu adım atölyedeki Parametre aramayı açar.
    title: 'Strateji atölyesi: parametre arama',
    text: [
      '1. Atölyede Strateji testi → Parametre arama (rehber şimdi açtı). Kayıtlı stratejini seç; koddaki sayılar tabloya dolar.',
      '2. Her sayı için başlangıç, bitiş ve adım yaz, test edilecek sembolleri seç, sağdaki düğmeye bas; üstünde kaç ayar deneneceği yazar.',
      '3. Sonuçlar en iyi Sharpe üstte sıralanır. 3\'ten az işlemli kombinasyonlar "İşlem yok" yazar, en iyi sayılmaz.',
      '4. İki parametrede sağlamlık haritası çıkar: komşular da iyiyse kural sağlamdır; ◆ sağlam bölgenin ortası. '
        + 'Her deneme sayılır.',
    ],
    target: () => $('parametre-araliklar'),
    page: 'parametre',
  },
  {
    // G-540 (12.12): ileri test sekmesi kalktı; yerine çapraz test (fikir başka sembollerde de çalışıyor mu?).
    title: 'Strateji atölyesi: çapraz test',
    text: [
      'Soru: strateji tek sembole şansla mı uydu, yoksa başka yerlerde de çalışıyor mu?',
      '1. Geriye dönük testte bir aday seçip "Başka sembollerde test et"e bas ya da burada kayıtlı bir strateji seç.',
      '2. Listeleri seç (ör. BIST100, SP100, Emtia) ve sağdaki düğmeye bas. Sadece geliştirme dönemi kullanılır.',
      '3. Liste başına: al-tut\'u yenen sembol sayısı, ortanca fark, şans olasılığı. Hisseler birlikte gittiği '
        + 'için "etkin sembol sayısı" kullanılır.',
    ],
    target: () => $('capraz-baslat'),
    page: 'capraz',
  },
];

let list = STEPS; // tanıtım turu (STEPS) ya da pencere anlatımları (TOPICS)
let index = 0;
let movedPage = false; // rehber sayfa değiştirdiyse kapanınca açıldığı sayfaya döner
let startPage = null;

function clearHighlight() {
  for (const node of document.querySelectorAll('.rehber-vurgu')) node.classList.remove('rehber-vurgu');
}

function overlaps(a, b) {
  return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
}

/** Kart vurgulanan öğenin üstüne gelmesin: önce üstte dener, örterse alta iner. */
function place(targets) {
  const card = $('rehber');
  card.classList.remove('rehber-altta');
  const rects = targets.map((node) => node.getBoundingClientRect());
  if (rects.some((rect) => overlaps(card.getBoundingClientRect(), rect))) card.classList.add('rehber-altta');
}

function render() {
  const step = list[index];
  const page = step.page ?? null;
  if (currentPage() !== page) {
    showPage(page);
    movedPage = true;
  }
  step.before?.();
  clearHighlight();
  const targets = [step.target?.()].flat().filter(Boolean);
  for (const node of targets) node.classList.add('rehber-vurgu');
  $('rehber-adim').textContent = `${index + 1} / ${list.length}`;
  $('rehber-konu').value = list === TOPICS ? String(index) : '';
  $('rehber-baslik').textContent = step.title;
  // Her satır ayrı öğe: çeviri (i18n.js) satır satır çalışır, numaralı adımlar alt alta durur.
  $('rehber-metin').replaceChildren(...stepText(step).map((line) => element('span', 'rehber-satir', line)));
  $('rehber-metin').scrollTop = 0; // uzun metin kaydırılmışsa yeni kart baştan okunur
  $('rehber-geri').disabled = index === 0;
  $('rehber-ileri').textContent = index === list.length - 1 ? 'Bitir' : 'İleri ›';
  place(targets);
}

// G-275: Vela.exe'nin penceresi gizli modda açılır, localStorage her kapanışta silinir. Asıl kayıt bilgisayardaki
// dosyadır (`/api/rehber`); localStorage sadece tarayıcıda hızlı yol ve sunucuya ulaşılamazsa yedektir.
function rememberLocally() {
  try { localStorage.setItem(KEY, 'goruldu'); } catch { /* saklama kapalı */ }
}

function markSeen() {
  rememberLocally();
  fetch('/api/rehber/goruldu', { method: 'POST' }).catch(() => { /* sunucuya ulaşılamadı: localStorage kalır */ });
}

function close() {
  $('rehber').hidden = true;
  clearHighlight();
  markSeen();
  if (movedPage && currentPage() !== startPage) showPage(startPage);
  movedPage = false;
}

/** Rehberi ilk adımdan açar (ilk açılışta ve Ayarlar → Detaylar'de). */
export function openGuide() {
  list = STEPS;
  index = 0;
  movedPage = false;
  startPage = currentPage();
  $('rehber').hidden = false;
  render();
  $('rehber-ileri').focus();
}

/** "Konu" listesi: tanıtım turu ve grup grup bütün pencereler. */
function fillTopics() {
  const select = $('rehber-konu');
  const tour = element('option', '', 'Tanıtım turu');
  tour.value = '';
  select.replaceChildren(tour);
  for (const name of TOPIC_GROUPS) {
    const group = element('optgroup');
    group.label = name;
    TOPICS.forEach((topic, number) => {
      if (topic.group !== name) return;
      const option = element('option', '', topic.title);
      option.value = String(number);
      group.append(option);
    });
    select.append(group);
  }
  select.addEventListener('change', () => {
    list = select.value === '' ? STEPS : TOPICS;
    index = Number(select.value);
    render();
  });
}

function seenLocally() {
  try { return localStorage.getItem(KEY) === 'goruldu'; } catch { return false; }
}

/** Rehber daha önce görüldü mü: bilgisayardaki kayıt ya da bu tarayıcının saklaması. */
async function seen() {
  const local = seenLocally();
  try {
    const response = await fetch('/api/rehber');
    if (!response.ok) return local;
    if ((await response.json()).goruldu) return true;
    if (local) markSeen(); // eski sürümde tarayıcıda görülmüş: bilgisayara da yaz
    return local;
  } catch {
    return local;
  }
}

export function setupGuide() {
  fillTopics();
  $('rehber-ileri').addEventListener('click', () => {
    if (index === list.length - 1) close();
    else { index += 1; render(); }
  });
  $('rehber-geri').addEventListener('click', () => {
    if (index > 0) { index -= 1; render(); }
  });
  $('rehber-gec').addEventListener('click', close);
  window.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !$('rehber').hidden) close();
  });
  $('ayarlar-rehber').addEventListener('click', () => {
    $('ayarlar-penceresi').close();
    openGuide();
  });
  seen().then((done) => { if (!done && $('rehber').hidden) openGuide(); });
}
