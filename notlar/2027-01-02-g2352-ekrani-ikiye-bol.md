# G-2352 · Ekranı ikiye böl

Soldaki çubukta "Ekranı ikiye böl": sağda ikinci bir fiyat grafiği açılır. Başta aynı sembolün haftalığıdır;
zaman dilimi ve sembol oradan değişir, seçim saklanır. İmleç iki grafikte birlikte gezer. Varsayılan kapalı.

- İkinci grafik mum ve hacim gösterir; göstergeler, çizimler ve işaretler yalnız ana grafiktedir.
- Sembol ayrıca seçilmediyse ana grafiği izler. Tür, renk, para birimi ve logaritmik ölçek ana grafikle aynıdır.
- Tekrar oynatırken bitmemiş hafta ya da ay gizlenir; yoksa o mum gelecek günleri de içerirdi.
- Haftalık ve aylık mumun zamanı dönemin son işlem günüdür; iki grafiğin eşlenmesi buna göre yapılır.
- Telefonda düğme yoktur (dar ekran).
- Sembol penceresi karşılaştırmanınkidir (`compared.pickSymbol`).

## İnceleme düzeltmeleri (aynı öneri)
- Yüzde ölçeğinde geç başlayan sembolün çizgisi eksenin sıfırından ölçeklenir; gizli ana sembol 4 sınırına sayılmaz.
- Gelecek tarihler: yarım gün örnek alınmaz, yaz / kış saati değişimi izlenir; sağdaki boşluğa konan çizim eksende yazan günü saklar.
- SOTT çizgisi ilk mumlarda -1000'den başlamaz; AL / SAT etiketleri üçlü kümede ve kenarda da üst üste gelmez.
- Çizimler yeniden gösterilince ya da başka bilgisayardan gelince sağdaki profile yer açılır; şerit boşluğu bölme boyunu izler.
