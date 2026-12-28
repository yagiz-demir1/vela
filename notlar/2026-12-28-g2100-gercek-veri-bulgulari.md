# G-2100, G-2101, G-2102, G-2103, G-2104, G-2105, G-2106, G-2107, G-2108, G-2109, G-2110, G-2111, G-2112, G-2113, G-2114, G-2115 · Gerçek veriyle denemenin bulguları

Kurulu program gerçek veriyle baştan sona denendi, iki turda 21 bulgu çıktı. Düzeltilenler:

- **G-2100** Tokyo kapandıktan sonra, sektörün ve nedenlerin o günkü fiyatı gelmeden Nedensellik'te Japon hissesi 500 veriyordu:
  bugün zaten elenmişken yeniden siliniyordu.
- **G-2101** MCP `measure_cause` her soruda 500 veriyordu. Gerçek tarihler nanosaniyeli, testlerdekiler mikrosaniyeliydi.
- **G-2102** Okunamayan kaynak adıyla yazılır, Python hatası yazılmaz. Arşiv indiyse uyarı çıkmaz: o başlıklar arşivle gelmiştir.
  Bilgisayarda kök sertifika yoksa istek programla gelen listeyle (certifi) yeniden denenir; denetim gevşemez.
- **G-2103** Program raporu al-tut'un gerisindeki stratejide benzer komşuları güçlü yan saymaz; "daha çok işlem" yalnız
  `FEW_TRADES`ten az işlemde önerilir; listede "günlerin %x'inde" en az bir sembolde demektir.
- **G-2104** Benzer şirket haberinin adı "Aynı sektörden Oracle haberi": sektörün oynadığını söylemez.
- **G-2105** Çapraz test önerisi varlık türüne göre: endeks ve dövizde öneri yok, emtiada "Emtia".
- **G-2106** Borsa ve sektör kutusundaki aynı haber tek olaydır, geniş katmanda kalır. 11 olayın adı iki dosyada eşitlendi.
- **G-2107** Piyasa bakışı Fed'i takvim gibi aralıkla yazar; gün "yürürlükte" günüdür, takvimdeki karar günüdür.
- **G-2108** Piyasaya göre maliyette kullanılmayan "10 bps" yerine "piyasaya göre" yazar.
- **G-2109** Dolar görünümünde "Büyüme ($)"; ipucu kur değişiminin içinde olduğunu söyler.
- **G-2110** "Rapora git" rapora kaydırır; raporun başında seçilen para birimi; Piyasa bakışı kaçıncı bölümde olduğunu yazar;
  Faktör testleri boşken ne yapılacağını söyler; Ucuzluk'ta "– (1)" yerine "–".
- **G-2111** Sonuç geçmişinde kullanıcının verdiği ad çevrilmez.
- **G-2112** Portföy testi gerçekte test edilen günleri ve "Listeye yıllık fark"ın neden boş olduğunu özetinde yazar.
- **G-2113** Parametre aramada hiçbir ayar al-tut'u geçmediyse skor "sağlam" diye övülmez; skor aynı kalır.
- **G-2114** Faktör sıralaması ve puanlama, seans bitmeden "kapanışı" demez.
- **G-2115** Gün yazmış durdurulan takip Takipte'de soluk durur: gereken süreye sayılır. Silme düğmesi eklenmedi: kötü sonucu silmek
  kalan takibin süresini haksız kısaltırdı.

## Karar: puan kuralları değişmedi
Al-tut'un gerisindeki stratejide Parametre adımı yine 15 puan verebilir: adım yalnız ayarlara bağlılığı ölçer, şans tavanı (40) puanı
zaten sınırlar. Yanlış olan rapor cümlesiydi.

## Kalan
- "Ne kadarı fiyatlandı"da yazılımın tek bağı bakır: ölçülmüş ama zayıf bağ; eleme kuralı onaylı tasarımdır.
- Haber arşivinde bölge etiketi sınıflandırmadan gelir: kod düzeltmesi yok, yeniden sınıflandırma gerekir.
- TCMB PPK akışı 382 gündür boş, Politico Europe okunamıyor: kaynak tarafı.
- İngilizce arayüzde hazır strateji kodu Türkçe: ürün kararı, soruldu.
- Küçükler: geniş ekranda raporun boş sağ yarısı, Nedensellik arama kutusunun yer değiştirmesi.
- `ec.europa.eu` düzeltmesi yerel sertifikalarla sınandı, kurulu programda denenmedi.
