# G-2020 · Strateji testi: dört adım, kayıt ve final kapısı (sunucu)

Rapordaki "Stratejiyi test et" düğmesinin sunucusu. Düğme ve ekran G-2021'de gelir; bu işte sayfa değişmedi.

- `POST /api/strategy-exam` `{record, lists}` Sonuç geçmişindeki kaydı Şans → Parametre → Çapraz → Final sırasıyla ölçer.
  Kurallar `research/exam.py`, kayıt `research/exam_store.py` (tablo `strategy_exams`), koşu `web/exam_api.py`.
- Ölçüm atölyenin hesabıdır: testin oturumu (`research_sessions`, kaynak "sinav") stratejinin kendisini ve komşu ayarları
  tutar, hepsi deneme sayılır, listelerde görünmez. Çapraz test liste başına Sonuç geçmişine yazılır.
- Durdurulan, hata veren ya da program kapanınca yarım kalan test, düğmeye yeniden basınca kaldığı adımdan sürer.

## Karar: aday ve final hakkı
- Aday = kodun kuralları, semboller, mum, maliyet ve varsayımlar. Ad, yorum, yazım ve başlangıç günü adayı değiştirmez;
  endeks listesi adıyla tanınır (üye değişince eski strateji yeniden finale girmesin).
- Final ilk üç adımdan biri kalırsa ya da ölçülemezse okunmaz. İstisna: sayı ayarı olmayan stratejinin parametre adımı.
- Final olasılığı finale giren strateji sayısıyla çarpılır: en çok %5 "geçti", al-tut'u geçip %5'i aşan "orta" (sınırda),
  geçemeyen "kaldı". Eski ekranlardaki bakışlar da sayılır; aynı sembol, ad ve ayarın tekrarı tek stratejidir.
- Eski düğmeyle finali açılmış aday yeniden açılmaz, kayıtlı sonucu kullanılır.
- Şans hükmü, komşu ayarlar ve çapraz test de sayıldıktan sonra yenilenir.

## Karar: komşu ayarlar
Her sayı ayarının %20 altı ve üstü (tam sayıda en az 1). 3 ayara kadar bütün bileşimler, fazlasında tek tek. Ortada
kullanıcının ayarı durur. Hata veren ya da 3'ten az işlem yapan komşu 0 sayılır.

## Karar: çapraz test
Birden çok liste tek hüküm alır, iki listedeki sembol bir kez sayılır. Hükmü olan adım başka listeyle yinelenmez.
Sembolü yetmeyen ya da yarım kalan teste liste eklenir; ölçülmüş liste çıkarılamaz, çünkü sonucu görülmüştür.

## Kalan
- Finalin öteki kapıları (tek testte "Final", adaydaki düğme) ekranla birlikte G-2021'de kapanır. O zamana kadar oradan
  finale bakmak mümkün; tek testte bakılan sonuç yeniden kullanılamaz, yalnız sayılır.
- Durdurma, süren çalıştırma ya da listenin çapraz testi bitince etkili olur.
- Açılışta işlem yapan stratejiyi çapraz test ölçemiyor: o adım "ölçülemedi" kalır, final açılmaz.
