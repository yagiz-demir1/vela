# G-1610 · Olay türü tablosunda sadelik ve hata geçişi

Tablo gerçek fiyatlarla, yavaş ve hatalı cevaplarla denendi.

- 11 türün bütün piyasaları üç dilde açıldı (168 görünüm; 1280, 400 ve 360 px): hata, boş ya da taşan yazı yok.
- 4 rastgele tıklama turu (toplam 2.200 adım, isteklerin %15'i hatalı): boş ekran, kaybolan odak ya da karışan tür yok.
- Fiyatlar hazırken bütün türlerin hesabı 0,2 sn, ekranda tablo 0,25 sn.
- Önceki dört parçanın incelemesinde çıkan hatalar kendi önerilerinde, testleriyle düzeltildi.

Kalıcı olanlar: her tür ve piyasayı açan test, 1 saniye sınırı, kapalı tür listesinde Home/End/PageUp/PageDown (ok tuşlarıyla
aynı hata: liste açılmadan ilk ya da son türün tablosu geliyordu).

Sadelik için yeni parça eklenmedi, ekrandan bir şey çıkarılmadı: ekranda tek seçim ve tek tablo var.
