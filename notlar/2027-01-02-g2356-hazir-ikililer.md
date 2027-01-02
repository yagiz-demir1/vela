# G-2356 · Hazır gösterge ikilileri

Göstergeler penceresinin son bölümü "Hazır ikililer": birlikte kullanılan iki gösterge tek tıkla eklenir (23 ikili;
18 gösterge ikilisi, 5 veri ikilisi: VIX + genişlik, F/K + PD/DD, faiz + enflasyon, tahvil).

- Grafikteki gösterge ikinci kez eklenmez; kullanıcının RSI 21'i varsa RSI 14 gelmez. SMA 50 + 200 gibi sabit
  uzunluklu ikililerde uzunluk da aranır. Gizli duran gösterge yeniden gösterilir.
- İkisi birden alt bölmelere sığmıyorsa (en çok 6) hiçbiri eklenmez, nedeni yazar.
- Grafikteki başka göstergeleri silmez. Aramada ("mfi") ikililer de çıkar.
- Tekrar oynatırken sanal al/sat denemesi (öneri 30) yapılmayacak: kullanıcı kararı.
- `app.js` ana dalla birleşince 551 satır oldu (sınır 550): Sepet, Geçmiş ve Takip kurulumu `long-term-pages.js`'e taşındı.

Testler: `tests/js/indicator-pairs.test.mjs`, `tests/tarayici/test_gostergeler.py`.
