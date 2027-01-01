# G-1298 · Açılışla işlem yapan stratejilerin yarım günlük adımları daha az işle kurulsun

Gün içi, gecelik ve açılış stratejilerinde (`zaman="gun_ici" | "gecelik" | "acilis"`) her sembolün günleri iki adıma
bölünür (`engine/sessions.py`, `half_days`). 90 sembollü atölye değerlendirmesinde sürenin %64'ü bu adımların
kurulmasına gidiyordu; kapanışta işlem yapan aynı değerlendirme dört beş kat kısa sürüyordu. Üç değişiklik:

- Açılış süzgeci (`usable_opens`) temiz mumlarda gruplama ve seri adımı olmadan çalışır (`_clean_opens`).
- `half_day_steps` süzgeci sembol başına bir kez çalıştırır (eskiden iki kez): `half_days` kullandığı açılışları
  verilen `seen` sözlüğüne yazar, "açılışı kullanılamayan günlerin payı" oradan ölçülür.
- Engeli iki yönde aynı olan adımlarda (tavan/taban kilidi yok) pozisyon adım adım gezilmeden bulunur (`_carried`);
  günler zaten gece yarısındaysa tarih dizini yeniden yuvarlanmaz.

Sonuçlar bit bit aynı (eski ve yeni kod ayrı süreçlerde, 38 iş, dört tur; iş listesi öneri açıklamasında). Çağrı
başına en kısa süre (6.500 gün): süzgeç 2,9 → 0,3 ms, sembolün adımları 9,4–9,9 → 1,8 ms (BIST kilit kuralıyla
10,7 → 2,5 ms). Atölye değerlendirmesi (eski ve yeni kod sırayla, altı çift, en kısa süre): 90 sembolde
1,5–1,6 sn → 0,73–0,85 sn (−%45 ile −%51), 5 sembolde ~125 → ~88 ms, tek sembolde ~49 → ~40 ms. Kapanışta işlem
yapan stratejinin süresi değişmedi (kontrol).

## Karar: kısa yolların kuralı dar, kalan her girdi eski adımlarda
- Süzgeç: düz `DataFrame`, dört fiyat sütunu float64, tarih dizininde boş gün yok ve çeyrekler geri gitmiyor.
  Tamsayı ya da float32 sütun, maskeli sütun, dönem dizini, karışık sıra eski gruplama yolundan geçer. Çeyrek
  numarası günün kendi saat dilimindeki tarihinden bulunur (1970'ten beri ay // 3): `yıl * 4 + çeyrek` ile aynı
  gruplar. Kopya payı tam sayılarla sayılır; eski yolun ortalaması da 0 ve 1'lerin toplamı olduğundan bölüm aynıdır.
- Engelli adımlar: hedefler float64 ve boşsuz, alım ve satım engeli her adımda aynı, sayılan kilit yok. Engelli
  adımın hedefi tutulan pozisyona eşitse eski döngü hedefin kendisini yazar; 0.0 ile -0.0 böyle ayrışır ve kısa
  yol bunu da korur (akla ilk gelen "son engelsiz hedefi taşı" çözümü 240 rastgele durumun 179'unda bit farkı
  veriyordu). Tavan/taban kilidi olan sembolde döngü kalır (`_stepwise`).
- `half_days` üç değer döndürmeye devam eder: dördüncü bir dönüş değeri var olan testleri ve çağıranları bozardı;
  ayrı bir işlev de yalnız testlerin kullandığı `half_days`'i geride bırakırdı (kullanılmayan işlev denetimi).

## Karar: bilinen tek davranış farkı
`half_day_steps(..., history=None)` eskiden ikinci süzgeç çağrısında `TypeError` verirdi; artık `half_days` gibi
`prices` kullanılır. Uygulamada böyle bir çağrı yok (iki çağıran da geçmişi verir).

## Kalan
- Kilit kuralı uygulanan sembolde (BIST, `limits="market"`) adımlar 0,7 ms daha uzun sürer; kilit varsa pozisyon
  döngüsü de çalışır (adım başına Python işi).
- Adımlar kurulduktan sonraki değerlendirme iki kat satırla çalışır (günde iki adım): 90 sembolde kalan sürenin
  çoğu orada.
- Toplu testte sembol başına işlem ölçüleri (`web/batch_api._trade_measures`) toplu test isteğinin %23'ü; ölçüldü,
  henüz ellenmedi.
