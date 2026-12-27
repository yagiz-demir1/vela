// Rehberin "her pencere" bölümü (G-1140, 23.12): her sayfa, sekme ve pencere ne işe yarar, nasıl çalışır.
// `covers`: anlatılan pencerenin anahtarı (sayfa:, sekme:, pencere:, ayar:, faktor:, nd:); tests/test_rehber_kapsam.py
// arayüzdeki her pencerenin burada olduğunu denetler: yeni pencere ekleyen buraya da anlatımını ekler.
import { $ } from './dom.js';

// Alt panel sekmesi kapalıysa açar (alarm düğmesi sol çubuktadır).
function openTab(id) {
  const tab = $(id);
  if (!tab || tab.getAttribute('aria-selected') === 'true' || tab.getAttribute('aria-pressed') === 'true') return;
  tab.click();
}

export const TOPIC_GROUPS = [
  'Grafik ekranı',
  'Strateji paneli',
  'Tarama sistemleri',
  'Piyasa bakışı',
  'Strateji atölyesi',
  'Haberler',
  'Ayarlar',
];

export const TOPICS = [
  {
    group: 'Grafik ekranı',
    title: 'Grafik ve izleme listeleri',
    covers: [],
    text: [
      'Sağdaki listede bir sembole basınca günlük mum grafiği açılır; "Sembol ara" ile listede olmayanı bulursun.',
      '"Sembol ara"ya basınca semboller bölümlere ayrılmış açılır: hisse, endeks, emtia, döviz, faiz, kripto, fon. Yazınca hepsinde arar; oklarla seç, Enter ile aç.',
      'Kendi listeni kurabilir, "+ Grafikteki sembol" ile ekleyebilir, satırları sürükleyerek sıralayabilirsin.',
      'Nasıl çalışır: fiyatlar ilk seçimde indirilir, bilgisayarda saklanır ve gecikmelidir (gün sonu).',
    ],
    target: () => document.querySelector('.izleme'),
  },
  {
    group: 'Grafik ekranı',
    title: 'Çizim araçları',
    covers: [],
    text: [
      'Soldaki çubuk: çizgiler, Fibonacci, hacim profili, ölçüm, dikdörtgen ve metin.',
      'Bir araç seç, grafikte noktalara tıkla. Çizime tıklayınca renk, kalınlık ve silme seçenekleri çıkar.',
      'Mıknatıs noktayı mum fiyatına yapıştırır; kilit ve gizle bütün çizimleri etkiler. Çizimler sembole göre saklanır.',
    ],
    target: () => $('cizim-araclari'),
  },
  {
    group: 'Grafik ekranı',
    title: 'Göstergeler ve kendi göstergen',
    covers: ['pencere:gosterge-ayarlari', 'pencere:gosterge-editoru'],
    text: [
      '"Göstergeler" menüsünden gösterge eklersin; faiz ve enflasyon serileri de buradadır.',
      'Piyasanın geneli: endeks hisselerinin yüzde kaçı yükselişte, VIX ve getiri eğrisi. Genişlik bir gün geriden gelir.',
      'Fiyat yapısı: kapanışın mumdaki yeri, tepe ve dip kırılımları, dolmamış boşluklar, TD sayımı.',
      'Seviyeler: hacim profilinin POC’si, Fibonacci, Camarilla ve CPR koşul kurarken de seçilir; tepe ve dip onaylanınca kullanılır.',
      'Uyumsuzluk: fiyat yeni dip yaparken gösterge yapmıyorsa boğa; işaret, dip onaylanınca (birkaç mum sonra) gelir.',
      'Mevsimsellik: bu takvim ayının önceki yıllardaki ortalama getirisi. En az 5 yıl ister; tek başına kanıt değildir.',
      'Göstergenin ayar penceresinde uzunluk ve çizgi biçimi değişir.',
      '"Kendi göstergen": Python fonksiyonu yazarsın; "Dene" ile denetlenir, kod ayrı süreçte sınırlı izinle çalışır.',
    ],
    target: () => $('gostergeler'),
  },
  {
    group: 'Grafik ekranı',
    title: 'Grafik ayarları ve katmanlar',
    covers: [],
    text: [
      'Grafik ayarları: para birimi (TL, USD, EUR), grafik türü ve renkler. Başka para birimi her günün kuruyla çevrilir.',
      'Üstteki düğmeler katman açar: temettü ve bilanço işaretleri, dünya olayları, log ölçek.',
      'Grafiği büyüt düğmesi panel ve listeyi gizler; Esc geri getirir.',
    ],
    target: () => $('grafik-ayarlari-dugmesi'),
  },
  {
    group: 'Grafik ekranı',
    title: 'Finansallar',
    covers: ['sayfa:finansallar'],
    text: [
      'Üstte "Finansallar": seçili hissenin oranları, gelir tablosu, bilanço ve nakit akışı.',
      'Grafiklerde kesikli çizgi en çok son 10 yılın ortancasıdır; benzer şirketlerle karşılaştırabilirsin.',
      'Endekste bu sekmenin adı "Bileşenler" olur: üyeler, ağırlıkları, sektör dağılımı ve genel bilgiler. Emtia ve dövizde finansal tablo yoktur.',
    ],
    target: () => $('sekme-finansallar'),
  },
  {
    group: 'Strateji paneli',
    title: 'Kod sekmesi',
    covers: ['sekme:kod', 'pencere:kural-penceresi'],
    text: [
      'Strateji kısa bir Python kuralıdır: ne zaman girilir, ne zaman çıkılır.',
      'Yazabilir, "Hazır stratejiler"den seçebilir ya da "Kural kurucu" ile göstergelerden kod yazmadan kurabilirsin.',
      'Nasıl çalışır: sinyal günün kapanışında oluşur, pozisyon çıkış koşuluna kadar korunur.',
    ],
    target: () => $('sekme-kod'),
    before: () => openTab('sekme-kod'),
  },
  {
    group: 'Strateji paneli',
    title: 'Test ayarları, varsayımlar ve risk',
    covers: ['pencere:varsayim-penceresi', 'pencere:risk-penceresi'],
    text: [
      'Dönem: Geliştirme (ayar yapılan veri) ve Final (saklanan veri; en sonda bir kez bak).',
      'Varsayımlar: işlem zamanı, ödünç maliyeti, para birimi ve nakit faizi. Maliyet her alım ve satımdan düşülür.',
      'Risk: zarar kes, kâr al, takip eden stop, limitli giriş, pozisyon boyutu ve azami düşüş sınırı.',
    ],
    target: () => $('test-ayarlari'),
    before: () => openTab('sekme-kod'),
  },
  {
    group: 'Strateji paneli',
    title: 'Sonuç sekmesi',
    covers: ['sekme:sonuc'],
    text: [
      'Son testin getirisi, en büyük düşüşü, Sharpe\'ı, al-tut farkı ve işlem listesi.',
      'Notlar sonucun neden yanıltabileceğini söyler (az işlem, şans, birkaç büyük işlem).',
      '"Raporu indir" her şeyi tek dosyaya yazar.',
    ],
    target: () => $('sekme-sonuc'),
    before: () => openTab('sekme-sonuc'),
  },
  {
    group: 'Strateji paneli',
    title: 'Kayıtlılar sekmesi',
    covers: ['sekme:kayitli'],
    text: [
      '"Kaydet" ile sakladığın stratejiler. Birine basınca kodu editöre gelir.',
      'Parametre arama, çapraz test ve alarm bu kayıtları kullanır.',
    ],
    target: () => $('sekme-kayitli'),
    before: () => openTab('sekme-kayitli'),
  },
  {
    group: 'Strateji paneli',
    title: 'Toplu test ve karşılaştırma',
    covers: ['sekme:toplu', 'pencere:karsilastir-penceresi'],
    text: [
      'Toplu test: editördeki kural listedeki her sembolde ayrı ayrı test edilir (sadece geliştirme dönemi).',
      'Karşılaştırma: birkaç stratejiyi ve al-tut\'u aynı sembolde, aynı dönemde yan yana test eder.',
      'Her sembol bir deneme sayılır; çok denemede "iyi" sonuç şansla da çıkar.',
    ],
    target: () => [$('sekme-toplu'), $('strateji-karsilastir')],
    before: () => openTab('sekme-toplu'),
  },
  {
    group: 'Strateji paneli',
    title: 'Alarm',
    covers: ['sekme:alarm'],
    text: [
      'Üç tür: fiyat seviyesi, formül koşulu ya da kayıtlı stratejinin sinyali.',
      'Alarm günlük kapanışa bakar; program açıkken 10 dakikada bir denetlenir. Kurulduğu günden öncesine bakmaz.',
    ],
    target: () => $('sekme-alarm'),
    before: () => openTab('sekme-alarm'),
  },
  {
    group: 'Tarama sistemleri',
    title: 'Tarayıcı',
    covers: ['sayfa:tarayici'],
    text: [
      'Bir koşul yazarsın (ör. rsi(close, 14) < 30); listedeki her sembolün son günlük mumunda denenir.',
      '"Koşul ekle" hazır koşulları verir; "İsteği kopyala" düz cümleyi bağlı yapay zekana formüle çevirtir.',
      'Ucuzluk analizi bulunanları kendi 10 yıllık geçmişi ve sektörüyle karşılaştırır.',
    ],
    siteText: [
      'Bir koşul yazarsın (ör. rsi(close, 14) < 30); listedeki her sembolün son günlük mumunda denenir.',
      '"Koşul ekle" hazır koşulları verir.',
      'Ucuzluk analizi bulunanları kendi 10 yıllık geçmişi ve sektörüyle karşılaştırır.',
    ],
    target: () => $('tarama-kosulu'),
    page: 'tarayici',
  },
  {
    group: 'Tarama sistemleri',
    title: 'Faktör testleri',
    covers: ['sayfa:faktor', 'faktor:bugun', 'faktor:puan', 'faktor:portfoy'],
    text: [
      'Bugünkü sıralama: hisseleri bir finansal orana göre bugün sıralar (test değil).',
      'Teknik temel puanlama: her hisseye 69 üzerinden puan verir; puan getiri tahmini değildir.',
      'Portföy testi: her dönem en iyi ve en kötü N hisseyi o gün bilinen verilerle seçip geçmişte dener.',
    ],
    target: () => $('sayfa-faktor'),
    page: 'faktor',
  },
  {
    group: 'Piyasa bakışı',
    title: 'Genel bakış',
    covers: ['sayfa:piyasa'],
    text: [
      'Üstte ana göstergeler ve günün en çok artan ve düşenleri; altta endeks, döviz, emtia, tahvil ve faiz sekmeleri.',
      'Son günlük kapanışa göre, gecikmeli. Satıra basınca grafiği açılır.',
      'Dövizde bir para seç: yalnız o paranın geçtiği pariteler kalır.',
      'Emtia fiyatları en yakın vadeli sözleşmenindir; adında "spot" yazan petrol peşin fiyattır.',
      'Spot petrol, ABD 2 yıllık, Almanya, Euro bölgesi ve Japonya faizleri resmî kaynaktan birkaç gün geç gelir; satırda tarihi yazar, grafiği yoktur.',
    ],
    target: () => $('sayfa-piyasa'),
    page: 'piyasa',
  },
  {
    group: 'Piyasa bakışı',
    title: 'Isı haritası',
    covers: ['sayfa:isi-haritasi'],
    text: [
      'Ülke ve endeks seç: her hisse bir kutudur. Kutunun boyu piyasa değeri, rengi seçtiğin dönemdeki değişimdir.',
      'Kesik çizgili kutunun piyasa değeri bilinmiyor. Veri son günlük kapanışa göredir (gecikmeli).',
      'Hisseye tıklayınca grafiği açılır, sektör adına tıklayınca o sektör büyür.',
    ],
    target: () => $('sayfa-isi-haritasi'),
    page: 'isi-haritasi',
  },
  {
    group: 'Piyasa bakışı',
    title: 'Sektör gezgini',
    covers: ['sayfa:gezgin'],
    text: [
      'Sırayla seç: ülke → endeks → sektör → şirket.',
      'Endeks seçersen sektörler o endeksin şirketleriyle sayılır.',
    ],
    target: () => $('sayfa-gezgin'),
    page: 'gezgin',
  },
  {
    group: 'Piyasa bakışı',
    title: 'Veri sağlığı',
    covers: ['sayfa:veri-sagligi'],
    text: [
      'Listedeki sembollerin verisinde eksik gün, eski veri, sıfır fiyat gibi sessiz hataları arar.',
      'Veriyi değiştirmez; sadece raporlar. Test sonucuna güvenmeden önce bak.',
    ],
    target: () => $('sayfa-veri-sagligi'),
    page: 'veri-sagligi',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Sonuç geçmişi',
    covers: ['sayfa:gecmis'],
    text: [
      'Her test ve Strateji atölyesinin her denemesi kendiliğinden kaydedilir.',
      'Satıra basınca eğrisi, geçtiği ve kaldığı sınavlar altında açılır; oradan başka teste gönderilir.',
      'İki ya da daha çok kutuyu işaretleyip "Karşılaştır"a basınca yan yana görünür.',
      'Sütun başlığı sıralar; satırdaki yıldız kaydı kendi adlandırdığın favori listelerine ekler.',
    ],
    target: () => $('sayfa-gecmis'),
    page: 'gecmis',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Geriye dönük test',
    covers: ['sayfa:arastirma'],
    text: [
      'Aday üç yerden gelir: kendi kodun, 13 kalıbın parametre çeşitleri ya da bağladığın yapay zeka programı.',
      'Her aday aynı ölçümle test edilir: al-tut\'a fark, kayan pencere ve şans olasılığı.',
      'Sanal portföy: kaydedilen strateji gerçek para olmadan bugünden ileriye izlenir.',
    ],
    siteText: [
      'Aday iki yerden gelir: kendi kodun ya da 13 kalıbın parametre çeşitleri.',
      'Her aday aynı ölçümle test edilir: al-tut\'a fark, kayan pencere ve şans olasılığı.',
      'Sanal portföy: kaydedilen strateji gerçek para olmadan bugünden ileriye izlenir.',
    ],
    target: () => $('sayfa-arastirma'),
    page: 'arastirma',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Kaldıraç, vadeli ve opsiyon (kodla)',
    covers: [],
    text: [
      '"Kendi stratejini yaz"da, Parametre aramada, tek, toplu ve çapraz testte çalışır; hazır kalıplarda yoktur.',
      'Kod giriş ve çıkış yerine katman döndürür: spot (varlığın kendisi), vadeli (kaldıraç ya da açığa satış), opsiyon.',
      'Başlamak için "Hazır örnek" menüsündeki "Kaldıraç, vadeli ve opsiyon" kodlarından birini seç, sayıları değiştir.',
      'Rapordaki "Katmanlar" tablosu her katmanın yılda ne kattığını, ne tuttuğunu ve teminat çağrılarını gösterir.',
      'Opsiyon primi tahminidir. Korunma kaybı azaltır ama prim öder: sonucu korumasız hâliyle karşılaştır.',
    ],
    target: () => $('sayfa-arastirma'),
    page: 'arastirma',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Sanal takip ayrıntısı',
    covers: [],
    text: [
      'Geriye dönük test sayfasında "Sanal portföyde takip" tablosunda bir takibin "Ayrıntı" düğmesine bas.',
      'O gün kaydedilen sinyallerin sonucu, aynı kodun bugünkü veriyle aynı günlerdeki testiyle yan yana gelir.',
      'Uyuşmayan gün varsa strateji geleceğe bakıyor ya da veri sonradan düzeltilmiş olabilir: test sonucuna güvenme.',
    ],
    target: () => $('sayfa-arastirma'),
    page: 'arastirma',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Parametre arama',
    covers: ['sayfa:parametre', 'pencere:arama-onayi'],
    text: [
      'Stratejinin sayılarına aralık verirsin; bütün kombinasyonlar seçtiğin sembollerde test edilir.',
      'Uzun aramada önce tahmini süre sorulur; arama başka sayfadayken de sürer.',
      'Sadece en iyi ayara değil, komşularının da iyi olup olmadığına bak (sağlamlık haritası).',
    ],
    target: () => $('parametre-araliklar'),
    page: 'parametre',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Çapraz test',
    covers: ['sayfa:capraz'],
    text: [
      'Aynı kural başka listelerin her sembolünde test edilir.',
      'Al-tut\'u yenme oranı yazı-turadan anlamlı biçimde yüksek değilse sonuç büyük olasılıkla şanstır.',
    ],
    target: () => $('capraz-baslat'),
    page: 'capraz',
  },
  {
    group: 'Strateji atölyesi',
    title: 'Strateji karması',
    covers: ['sayfa:karma'],
    text: [
      'Birden çok strateji aynı sermayeyi paylaşarak geçmişte birlikte test edilir (pay boşsa eşit).',
      'Benzerlik tablosu stratejilerin birlikte hareket edip etmediğini gösterir: benzer olanlar riski dağıtmaz.',
    ],
    target: () => $('portfoy-test-et'),
    page: 'karma',
  },
  {
    group: 'Haberler',
    title: 'Olaylar',
    covers: ['sayfa:olaylar'],
    text: [
      '2000 yılından bugüne dünya olayları ve büyük ülke seçimleri; en yenisi üstte, solda tarih cetveli.',
      'Başlığa bas: ne oldu, ne kadar sürdü, sonrasında piyasalar ne yaptı. Sayılar nedeni kanıtlamaz.',
      'Tür seç: o türün bütün örnekleri tek tabloda, sonrasında 1 gün, 1 hafta ve 1 ay; şans olasılığıyla.',
    ],
    target: () => $('sayfa-olaylar'),
    page: 'olaylar',
  },
  {
    group: 'Haberler',
    title: 'Ekonomik takvim',
    covers: ['sayfa:takvim'],
    text: [
      'Faiz kararları, enflasyon ve istihdam: resmi tarihler ve açıklanan değerler; kaynak merkez bankaları ve istatistik kurumları.',
      'Üstte beş merkez bankasının bugünkü faizi ve son değişikliği; basınca sıradaki karar açılır. Fed faizi aralıktır.',
      'Soldaki ayda renkli nokta olay günüdür; güne bas, listede oraya git. Alttaki renkler türe göre süzer.',
      'Satıra bas: olayın geçmişi ve resmi sayfası. Enflasyon yıllık, tarım dışı istihdam aylık değişimdir.',
      'Takvim her gün yenilenir; Son güncelleme yazısına basınca hemen indirir. Saatler Ayarlar → Arayüz → Saat seçimine göredir.',
    ],
    target: () => $('sayfa-takvim'),
    page: 'takvim',
  },
  {
    group: 'Haberler',
    title: 'Başlıklar',
    covers: ['sayfa:basliklar'],
    text: [
      'Merkez bankası duyuruları ve şirket bildirimleri (KAP, SEC, NSM).',
      'Sadece başlık, kaynak ve zaman saklanır; başlığa basınca kaynağı tarayıcıda açılır.',
    ],
    target: () => $('sayfa-basliklar'),
    page: 'basliklar',
  },
  {
    group: 'Haberler',
    title: 'Haber arşivi',
    covers: ['sayfa:haber-arsivi'],
    text: [
      'Dünya ve Türkiye kaynaklarından başlıklar; her biri bir kez sınıflanır: olay türü, bölge, önemli mi.',
      'Süzgeçlerle daralt; "En az 3 kuruluş" aynı olayı birkaç kaynağın yazdığını gösterir.',
      'Arşiv onaylı hesapla gizli depodan iner.',
    ],
    target: () => $('sayfa-haber-arsivi'),
    page: 'haber-arsivi',
  },
  {
    group: 'Ayarlar',
    title: 'Ayarlar: görünüm ve açılış',
    covers: ['pencere:ayarlar-penceresi', 'ayar:tema', 'ayar:dil', 'ayar:saat', 'ayar:acilis'],
    text: [
      'Sağ üstteki dişli → Arayüz: tema, çizgi rengi, saat ve açılış ekranı. Dil ayrı bölümdür (Dil / Language).',
      'Açılış ekranı: son kaldığın yer ya da seçtiğin sabit ekran.',
    ],
    target: () => $('ayarlar'),
  },
  {
    group: 'Ayarlar',
    title: 'Üye olma ve hesap',
    covers: ['ayar:hesap'],
    text: [
      'Ayarlar → Hesap. Hesap isteğe bağlıdır; program hesapsız da çalışır.',
      '"Üye ol": e-posta ve en az 8 karakterlik şifreyi iki kez yazıp "Hesap aç"a bas. Unutulan şifre e-postayla yenilenemez.',
      'Ayarların ve listelerin hemen eşitlenir; başka bilgisayarın kodu sen ekleyince çalışır. Veri paketi onaydan '
        + 'sonra iner: kodu verene ilet.',
    ],
    target: () => $('ayarlar'),
  },
  {
    group: 'Ayarlar',
    title: 'Ayarlar: veri ve yedek',
    covers: ['ayar:veri', 'ayar:yedek'],
    text: [
      'Veri: "Şimdi güncelle" kayıtlı fiyatları yeniden indirir; onaylı hesapla gece paketi kullanılır.',
      'Veri → Yedekleme: kayıtların tek dosyaya yazılır; anahtarlar yedeğe girmez.',
    ],
    siteText: ['Veri: fiyatlar her gece sunucuda yenilenir; burada son güncelleme görünür.'],
    target: () => $('ayarlar'),
  },
  {
    group: 'Ayarlar',
    title: 'Ayarlar: entegrasyon ve detaylar',
    covers: ['ayar:yapay', 'ayar:hatalar', 'ayar:hakkinda'],
    text: [
      'Entegrasyon: "Yapay zekânı bağla" Claude Code, Codex, Cursor ya da Gemini CLI\'yi Velmast\'a bağlar (MCP).',
      'Velmast yapay zekaya anahtar istemez; işi bağladığın program kendi hesabınla yapar.',
      'Detaylar: rehber, hata kaydı (bilgisayarda kalır), sürüm ve güncelleme.',
    ],
    siteText: [
      'Detaylar: rehber, hata kaydı (sitede sana ayrılan alanda) ve sürüm.',
    ],
    target: () => $('ayarlar'),
  },
];
