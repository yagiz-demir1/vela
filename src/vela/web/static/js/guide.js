// İlk açılış rehberi (G-201): yeni kullanıcıya Vela'nın ne olduğu, veri, ilk strateji ve ilk test.
// G-275 (11.12): tarayıcı ve Strateji atölyesi de anlatılır (G-844: parametre adımı atölyedeki Parametre aramayı açar) (12.12'den beri 12 adım; İlişki istatistiği iki adım). Bu adımlar ilgili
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
      'Velmast bir strateji araştırma aracıdır: fikrini geçmiş veride, işlem maliyetleri dahil test eder ve al-tut ile '
        + 'karşılaştırır. İşlem yapmaz, aracı kuruma bağlanmaz. Sonuçlar geçmişi ölçer; yatırım tavsiyesi değildir.',
      'Bu rehber bir fikri baştan sona test etmeyi adım adım gösterir. Çerçeveli öğeyi rehber açıkken deneyebilirsin.',
      'Her pencerenin anlatımı için yukarıdaki "Konu" listesini kullan.',
    ],
  },
  {
    title: 'Veri: bir sembol seç',
    text: [
      '1. Sağdaki listeden bir sembole bas ya da üstteki "Sembol ara" kutusuna adını yaz.',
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
      '3. Kuralı "Kaydet" ile sakla. "Final" dönemi (Test ayarları) ayrılmış veridir; en sonda bir kez bak.',
    ],
    target: () => $('strateji-test-et'),
  },
  {
    title: 'Tarayıcı',
    text: [
      '1. Üstte Tarama sistemleri → Tarayıcı (rehber şimdi açtı).',
      '2. Kutuya bir koşul yaz ya da alttaki örneklerden birine bas (ör. close > sma(close, 200)).',
      '3. Listeyi seç ve "Tara"ya bas: koşulu son günde sağlayan semboller listelenir.',
      '4. Bir satıra basınca o sembolün grafiği açılır; oradan stratejiyi o sembolde test edebilirsin.',
    ],
    target: () => $('tarama-kosulu'),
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
      '1. İsteğini yaz ve "Fikir üret ve test et"e bas. Model strateji önerir, Velmast onu aynı kurallarla test eder.',
      '2. Üç seçenek var: "Kendi stratejini yaz", "Kalıplarla backtest" (ikisi anahtarsız) ve "Yapay zekayla" (Gemini anahtarı ister). Sonuç geçmişi ölçer; geleceği garanti etmez.'
        + ' "Kalıplarla backtest"te göstergelerden, kendi yazdıkların dahil, kod yazmadan kendi koşullarını kurarsın.',
      '3. Gemini anahtarı Google AI Studio\'dan ücretsiz alınır; nasıl alınacağı ve girileceği yer: Ayarlar → Entegrasyon.',
    ],
    target: () => $('sayfa-arastirma'),
    page: 'arastirma',
  },
  {
    // G-844 (19.12): grafik altındaki Tarama sekmesi kalktı; bu adım atölyedeki Parametre aramayı açar.
    title: 'Strateji atölyesi: parametre arama',
    text: [
      '1. Atölyede Parametre arama (rehber şimdi açtı). Kayıtlı stratejini seç; koddaki sayılar tabloya dolar.',
      '2. Her sayı için başlangıç, bitiş ve adım yaz, test edilecek sembolleri seç, "▶ Aramayı başlat"a bas.',
      '3. Sonuçlar en iyi Sharpe üstte sıralanır. 3\'ten az işlemli kombinasyonlar "İşlem yok" yazar, en iyi sayılmaz.',
      '4. İki parametre değiştiyse sağlamlık haritası çıkar: en iyi ayar komşularında da iyiyse kural daha sağlamdır; '
        + '◆ sağlam bölgenin ortası. Her kombinasyon bir deneme sayılır.',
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
      '2. Listeleri seç (ör. BIST100, SP100, Emtia) ve "Çapraz test et"e bas. Sadece geliştirme dönemi kullanılır.',
      '3. Her liste için: al-tut\'u kaç sembolde yendi, ortanca fark ve bu oranın şansla çıkma olasılığı. Aynı '
        + 'piyasadaki hisseler birlikte hareket ettiği için sayı "etkin sembol sayısı"yla küçültülür.',
    ],
    target: () => $('capraz-baslat'),
    page: 'capraz',
  },
  {
    // 12.12: sekme neden-sonuç kanıtlamaz; olaydan sonra piyasaların nasıl tepki verdiğinin istatistiğini tutar.
    // Bunu kimse kendiliğinden tahmin etmez, bu yüzden adımları tanıtımda anlatılır.
    title: 'İlişki istatistiği nasıl çalışır?',
    text: [
      'Bu sekme bir olaydan sonra piyasaların nasıl tepki verdiğinin istatistiğini tutar: olay olunca hedef ne yaptı, '
        + 'olağan günlerden farklı mı?',
      '0. Önce "Veriyi hazırla": bütün semboller, faizler, makro seriler (enflasyon, büyüme, işsizlik, güven), takvim '
        + 'olayları ve jeopolitik risk endeksi 2000\'den bugüne gün gün tek bir tabloda hizalanır. Bütün ölçümler bu '
        + 'tablodan yapılır; ilk sefer birkaç dakika sürer.',
      '1. Bir olay seçilir (ör. TCMB faiz artırdı). Her olay gününden 1, 5 ve 20 iş günü sonra hedefin yükselip '
        + 'yükselmediği sayılır.',
      '2. Aynı sayım olağan günlerle (taban oran) karşılaştırılır. Ör. olaydan sonra %62 yükseldi, olağan günlerde %53.',
      '3. Farkın şans eseri çıkıp çıkamayacağı test edilir; çok deneme yapıldıysa düzeltilir. 30\'dan az olay varsa '
        + 'sonuç "yetersiz" yazar.',
      '4. Sonuç ilişkidir, kanıt değil: ortak bir üçüncü neden (ör. küresel risk iştahı) aynı tabloyu üretebilir.',
    ],
    target: () => $('nd-hazirla'),
    page: 'nedensellik',
  },
  {
    title: 'İlişki istatistiği: soru ve zincir',
    text: [
      '1. Soru: sorunu yaz ve "Sor"a bas (ör. "TCMB faiz artırırsa GARAN ne olur?"). Gemini sadece soruyu sınıflar; '
        + 'bütün sayılar ölçümdür.',
      '2. Diğer bölümler → Zincir: "Neden" listesinden seriyi, yanındaki ikinci kutudan hangi günlerin olay sayılacağını '
        + 'seçersin. Fiyatta sert yükseliş ya da düşüş (en uç %10 gün), faizde artırım ya da indirim, makro seride '
        + 'yükseldi ya da düştü, takvimde olay günü.',
      '3. "Zincir kur": yazdığın gelişmeden Gemini neden-sonuç zincirleri kurar. Mekanizma "YZ çıkarımı" diye '
        + 'etiketlenir; sadece ölçülebilen adımlar motorla ölçülür.',
      '4. Bütün sonuçlar geçmişteki ilişkiyi gösterir; yatırım tavsiyesi değildir. Rehber Ayarlar → Detaylar\'den '
        + 'yeniden açılır.',
    ],
    target: () => [$('nd-tek-sor'), $('nd-tek-zincir')],
    page: 'nedensellik',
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
