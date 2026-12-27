# G-1980, G-1981, G-1982 · Haber arşivinde yalnız oynatan ve geniş yazılan haber kalır

Arşive günde 300–400 başlık giriyordu; piyasayı gerçekten oynatan haber günde birkaç tane. Kural `vela.causal.headline_rule`'da:

1. **Modelden önce (G-1980).** Ekonomi ya da şirket sözü, tanınan şirket adı, koruma kalıbı, resmî kurum taşımayan ve benzerini üç
   kuruluşun yazmadığı başlık modele gitmez, kaydedilmez. Söz listesi: `veri/haber/piyasa_sozleri.csv`.
2. **İki kapanış sonra (G-1981).** Olay şu durumlarda kalır: şirketin hissesi normalinin 2 katı oynadı; endeks ya da emtia o kadar
   oynadı ve en az 3 kuruluş yazdı; ekonomi, enerji, ticaret, finans ya da şirket türünde ve en az 3 kuruluş yazdı. Kalan olaydan
   tek satır durur, çıkanların yalnız olay kimliği, kaynağı ve günü iz dosyasında kalır.
3. **Eski satırlar (G-1982).** Aynı kural ilk taramada kayıtta duranlara da uygulanır. Çıkanlar kayıt dalının geçmişinde ve ayrı
   yedekte durur.

## Ölçüm (gerçek kayıt, 11–27.12.2026)
- Eski satırlar: 18.266 satırdan 15.541'i çıkıyor. 11–23.12'den 102 olay kalıyor (günde 1–18, ortalama 8); 2.600 kadar satır iki
  kapanışı bekliyor (Noel tatili).
- Modele giden pay yaklaşık %50. En az 8 kuruluşun yazdığı 54 olayın 53'ü ön elemeyi geçti.
- Ön eleme, kuralın saklayacağı 93 olayın 7'sini kaybettirdi. Söz listesi aynı günlere bakılarak yazıldı: gerçek kayıp daha büyük
  olabilir. Bakılmamış iki günde (24–25.12) geniş yazılan 8 olayın 2'si kayboldu; sayı küçük.
- Modele gitmeyen benzer başlıkların kaynağı da sayılıyor (`echoes`); aynı benzerlikteki çiftlerin %73'üne model de aynı olayı yazmıştı.
- Hafta sakindi: borsanın sert oynadığı bir gün bu dönemde yok.

## Karar: endeksin oynaması tek başına yetmez
Yoksa borsanın oynadığı gün o bölgenin her haberi kalırdı (17.12'de 14 ilgisiz olay). Kuruluş şartı bu yüzden var; şirketin kendi
hissesi oynadıysa şart aranmaz, çünkü şirket haberini çoğu kez tek kuruluş yazıyor.

## Karar: fiyat yoksa silinmez
Fiyatı alınamayan olay sonraki taramayı bekler; 30 gün gelmezse olduğu gibi kalır. Fiyatların yarısından çoğu alınamazsa iş kırmızı biter.

## Kalan
- Fiyat yalnız adı tanınan şirkette ölçülür; öbür şirket haberi ancak 3 kuruluş yazdıysa kalır.
- Savaş, seçim gibi siyasi haber piyasa oynamazsa iki kapanış sonra çıkar; `news_today` onu yalnız o süre içinde gösterir.

## Yan düzeltme
- `test_unfinished_candle_is_not_a_move` 22.30–24.00 UTC arasında düşüyordu (gün o saatte bitmiş sayılır): testin saati öğlene sabitlendi.
