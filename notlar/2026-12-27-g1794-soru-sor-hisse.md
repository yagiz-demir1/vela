# G-1794: Soru sor, seçilen hisseyle

"Brent petrol bir haftada belirgin artınca, Türk Hava Yolları borsadan farkı aynı hafta ne yaptı?" Sonuç listesinin başında artık "Hisse" ve
"Hisse, borsadan farkı" var; hisse yanındaki kutudan aranır. Seçim Etkiler ve "Ne kadarı fiyatlandı" ile ortaktır, bölüm onunla açılır.

- `causal/weekly.py`: `with_stock` seçilen hisseyi seri olarak ekler (`stock`, `stock_rel`); okuyan işlevler seri listesini alır.
- `web/questions_api.py`: `ask` yolunda `symbol`. Yalnız listedeki hisseler (öteki 404).
- Çeviri: "1 Ursachen" ve "1 causes" tekil oldu.

## Kararlar
- **%60'tan sert hafta sayılmaz**, yalnız hissede: gerçek fiyatlarda BIST hisselerinin üçte birinde (293'ün 98'i), ABD'de 646'nın 71'inde
  böyle hafta var; BIST'te günlük sınır %10 olduğu için bunlar bölünme düzeltmesi hatasıdır (THYAO 2005'te bir haftada 900 kat). Tek hafta
  ortalamayı ve şans ölçümünü bozardı. Bedeli: gerçekten bu kadar oynayan hafta da (GME 2021) sayılmaz; ekranda ipucu olarak yazar.
- **Hisse, karşılaştırıldığı sepetten çıkar** (DHI ile konut üreticileri, EKGYO ile GYO): kendi kendini açıklamasın.
- **Tokyo:** başka borsaların kapanışı ertesi güne yazılır (Etkiler'deki gibi); cuma akşamı New York, sonraki haftaya düşer.
- Fiyatı sıfır ya da eksi görünen gün hareket sayılmaz (faizler dışında).
- **Ayrılmış dönem kuralı aynı:** "aynı hafta" geçmişi açıklar ve son dönemi okur, "sonraki hafta" 29.11.2024'ten önce durur. Yapay zekâ
  bağlantısı hisse hedefini kullanmaz.

## Gerçek veriyle deneme (belirgin artış, borsadan fark, aynı hafta)
Beklenen yönler çıktı: petrolde Exxon +%2,0, BP +%2,5, Lufthansa −%1,1, ANA −%1,0; ABD faizinde JPMorgan +%1,7, MUFG +%1,0 (şans ≤ %2,5).
THY petrolde −%0,4 (şans %5), faizde etki yok; Pegasus ve Apple'da ayırt edilemiyor.

## Testler
`tests/test_questions.py`, `tests/tarayici/test_nedensellik_soru.py`, `tests/js/i18n-de.test.mjs`.
