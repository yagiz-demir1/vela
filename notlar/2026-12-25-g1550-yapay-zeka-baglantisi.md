# G-1550, G-1551, G-1552, G-1553, G-1554 · Yapay zekâ bağlantısı (MCP)

Kullanıcının kendi yapay zekâ programı (Claude Code, Gemini CLI, Codex, Cursor, MCP destekleyen her program) Velmast'ı ekrana
tıklamadan kullanır: tek test, karşılaştırma, çapraz test, karma, atölye araması
(şans testiyle), tarama, sonuç geçmişi, favoriler, kayıtlı stratejiler. 21 araç, `src/vela/ai_link`. Ayarlar → Yapay zeka'dan
açılır; kurulum metni programa göre hazırdır. Araçların kendi hesabı yoktur: sayfanın yollarını çağırırlar, bu yüzden testler Sonuç
geçmişi'ne yazılır ve deneme sayısına girer. Varsayımlar ekranın varsayılanlarıdır (test JS sabitiyle karşılaştırır).

- G-1550: `POST /mcp` kapısı ve anahtar. Varsayılan kapalı.
- G-1551: süreç içi istek, 40 saniyeyi aşan test arka planda iş olur, yardımcı numarasıyla sorar.
- G-1552: eğriler atılır; final dönemini gören kayıt gizlenir.
- G-1553: araçlar ve İngilizce rehber (kod dili, vadeli, opsiyon, stop, ölçüler).
- G-1554: favori ekleme. Sayfa favorileri değiştirmeden önce dosyadaki son hâli okur; önce eski hâli geri yazardı.

## Karar: herkesin kendi yapay zekâsı
Bağlantı yayımlanan programın parçasıdır ve tek bir sağlayıcıya bağlı değildir. Anahtar, favoriler ve denemeler her kullanıcının
kendi bilgisayarındadır. Kapalı sitede uzaktan bağlantı ayrı iştir: aynı araçlar kullanılır, kimlik kapıdan (G-1315) gelmelidir.

## Karar: programın içinde HTTP, ayrı süreç değil
Ayrı süreç (stdio) exe'yi ikinci kez açardı (~24 sn) ve aynı veritabanına iki program yazardı. Kütüphanesiz: kullanılan kısım
beş yöntem. Bedeli: Velmast açık olmalı ve yalnız yerel HTTP destekleyen program bağlanır; Claude'un sohbet penceresi
yerelde yalnız stdio destekler, ona köprü gerekir.

## Karar: neler araç değildir
Final dönemi, dönem sınırı, silme, üstüne yazma, kâğıt işlem, alarm, anahtar, yedek, hesap, Gemini'ye giden işler. Tanınmayan alan
hatadır. Ham fiyat da verilmez: fiyata bakıp kural seçmek sayılmayan denemedir. Yalnız bağlantıdan başlatılan arama durdurulabilir.

## Karar: güvenlik sınırı
İstek 127.0.0.1'e gelmeli, `Origin` taşımamalı (hiçbir web sayfası giremez) ve anahtarı taşımalı; site kipinde yol yoktur. Aynı
bilgisayarda aynı kullanıcıyla çalışan bir program anahtar dosyasını okuyabilir; öteki yollar da ona zaten açıktı, bu iş onu
değiştirmez.

Tarama bugünün fiyatlarını, yani ayrılmış dönemin içini gösterir. Bu yüzden en çok 260 mum geriye bakabilir ve rehber kural seçmede
kullanılmamasını söyler; kısa süreli getiriyi görmek tamamen engellenmez.
Bağlantı kapatılınca sırada bekleyen testler düşer, bağlantının araması durur; başlamış test biter.

## Kalan
- Denenen: Claude Code, Gemini CLI, resmî MCP istemcisi bağlandı; Codex ayarı okudu. Cursor metni belgesine göre yazıldı, denenmedi.
- Karma test ekranda da Sonuç geçmişi'ne yazılmıyor; bağlantıdan da yazılmaz (denemeler sayılır).
- 8000 numaralı kapı doluysa program başka kapıda açılır; o zaman komut yeniden kopyalanmalı.
