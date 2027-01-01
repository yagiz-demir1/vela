# G-2025: "Strateji testi" menüsü

- Geriye dönük test, Parametre arama ve Çapraz test ayrı atölye sekmesi değil: "Strateji testi" başlığının altında ikinci şeritte.
  Atölyenin sekme sayısı altıdan dörde indi.
- Sayfaların iç adları (`arastirma`, `parametre`, `capraz`) aynı: hatırlanan sayfa, tarayıcının geri tuşu, kayıtlardaki "gönder"
  düğmeleri ve rehber değişmeden çalışır. `pages.js`te sayfanın `inner` grubu var; grup düğmesi son açılan testi açar.

## Karar

Alt başlıklar kısaltılmadı (onaylı taslakta "Geriye dönük", "Parametre", "Çapraz" yazıyordu). Neden: rehber, notlar ve düğmeler sayfaları
tam adıyla anıyor; iki ayrı ad kullanıcıyı karıştırırdı.

## Test

`tests/tarayici/test_atolye.py`: üç test tek başlıkta, son test hatırlanır, geri ve ileri tuşu, taşınmadan önce hatırlanan sayfa, telefon.
