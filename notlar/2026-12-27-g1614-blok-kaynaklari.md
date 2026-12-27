# G-1614: Blokların kaynakları

Nedensellik ekranının üçüncü işi: her bloğun yanına o günlerde ne açıklandığı yazılır. "Aynı günlerde" demektir, neden olduğunu kanıtlamaz.

- `vela.causal.block_sources`: bilanço, şirket bildirimi, arşivdeki başlık, ülkenin faiz kararı ve dünya olayı satırlarını üretir
  (`earnings`, `filings`, `headlines`, `rate_decisions`, `world`), `attach` bloklara dağıtır. Kapalı kaynak ötekileri düşürmez (`gather`).
- `vela.data.company_filings`: bildirimler. ABD'nin beş yılı `veri/bildirimler/abd-8k.csv.gz`de (639 hisse, 41.747 bildirim, 446 KB; exe
  paketinde). Sonrası, Türkiye ve İngiltere bilgisayardaki başlık arşivinden.
- Bilanço olayı saatini de taşır (`corporate_actions`, `at`); Yahoo tarihleri beş ülkede de geliyor (11 hisse denendi; THYAO'da 2022
  sonundan önce kayıt yok).
- Tokyo'nun 05.11.2024'e kadar 15.00'te kapanması `market_close.close_time`a taşındı: artık bütün Tokyo hisselerinde geçerli.

## Kararlar
- **Haber, duyulduktan sonraki ilk kapanışın gününe yazılır.** New York'ta 16.05'teki bilanço ertesi günün bloğundadır.
- **Faiz dosyası yürürlük gününü tutar.** 2024–2026 takvimiyle karşılaştırıldı: ABD, Türkiye ve Japonya'da karar 1 iş günü, ECB'de 6 gün
  önce; İngiltere'de aynı gün. Takvimin başladığı günden sonra takvim kullanılır. Yalnız faizi değiştiren kararlar yazılır.
- **8-K listesi dosya olarak pakette.** SEC, iletişim adresi vermeyen program isteğini istemez. Liste `data.sec.gov`dan bir kez alındı; başlık
  arşivi 22.11.2026'da başladığı için sonrası oradan tamamlanır. Programı sonradan kuran kullanıcıda arada boşluk kalmasın diye dosya
  arada bir yenilenmeli.
- **Her gün olan duyuru kaynak sayılmaz:** yılda 20'den çok "yatırımcı açıklaması" ya da "öteki olay" bildiren şirkette (ör. News Corp ~240)
  bu iki madde atılır. Aynı olayın başlıkları bir blokta bir kez, en eskisiyle yazılır.
- Haber arşivi yoksa kaynak "kapalı" görünür, "haber yok" denmez.
- Yalnız ek, genel kurul ya da borç kaydı taşıyan 8-K kaynak sayılmaz.

## Ölçüm (gerçek fiyat, 2022–2026, 30 hisse, 1.398 blok; bilanço tarihleri hariç)
| Ülke | Kaynağı olan blok | Aynı bloklar 7 ve 13 iş günü kaydırılınca |
|---|---|---|
| ABD | %41 | %14 |
| Almanya | %18 | %7 |
| Türkiye | %15 | %10 |
| İngiltere | %13 | %9 |
| Japonya | %9 | %5 |

ABD bildirimlerinde fark en açık (%32'ye karşı %8). ABD dışında bağ, bilanço tarihleri eklenmeden zayıf. Türkiye'de faiz kararı bloklara
rastgele günlerden daha sık denk gelmiyor (%4'e karşı %7).

## Testler
`tests/test_block_sources.py`; `tests/test_corporate_actions.py` (saat), `tests/test_masaustu.py` (paket).
