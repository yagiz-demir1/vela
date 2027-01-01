# G-2241, G-2242, G-2243, G-2244, G-2245, G-2246, G-2247, G-2248 · Bilinen açık hatalar

- **G-2241:** Çapraz testte ilk hafta bitmeden batan strateji al-tut'la berabere sayılıyordu (fark 0). Artık kayıp, kendi
  haftasında; ikinci gün batanın Sharpe'ı hesaplanamasa da satırı sayımda kalır. İkinci haftadan sonra batanlar önceden de doğruydu (G-2200).
- **G-2242:** Katmanlı stratejide (spot, vadeli, opsiyon) hesapların payını her gün eşitlemenin maliyeti toplam getirideydi, ama
  işlem getirisinde, kazanan işlem oranında ve kâr faktöründe yoktu. Artık onlarda da var; G-2129 notundaki "her kâr faktöründe
  var" sözü ancak şimdi doğru. "En iyi 5 işlem olmadan" hesabında, son gün hâlâ açık olan çıkarılmış işlem o günün
  eşitlemesini ödemez.
- **G-2243:** Tek satırlık gün içi tabloda portföy motoru hata veriyordu.
- **G-2244:** Altı modül tek başına yüklenemiyordu (döngüsel içe aktarma); `tests/test_hiz_g1081.py` tek başına çalışmıyordu.
  Göstergenin tanımı ve kaydı `indicators/definitions.py`ye taşındı; `registry` aynı adları vermeye devam eder.
- **G-2245:** Parametre arama ve Çapraz test piyasaya göre maliyet kullanırken "10 bps" gösteriyordu (G-2108'in kalanı).
- **G-2246:** Strateji yolu Nedensellik modüllerini yüklemiyor; bunu artık bir test koruyor.
- **G-2247:** Raporda yanı boş kalan yarım bölüm tam genişlik olur.

- **G-2248:** Çapraz test, aynı kodun daha önce ölçüldüğü bütün sembolleri keşif sayar.

## Karar: keşif sembolleri bütün eski kayıtlardan bulunur (G-2248)
Önce yalnız "gönder" ile bağlı sonuçların sembolleri çıkarılıyordu (G-1264). Strateji zaten iyi çıktığı sembollerde yeniden
sınanırsa test yanlışlıkla daha kolay geçer. Ad, ayar değeri, yorum ve boşluk kodu başka yapmaz. Hatayla biten deneme ve çapraz
testlerin kendi listeleri sayılmaz; yoksa test yinelenemezdi. Çok denenmiş kodda 5 sembol kalmayıp hüküm çıkmayabilir.

## Kalan
Eski kayıtlar yeniden hesaplanmaz. Tek testte ilk günün alış maliyeti toplam getiriye girmez (5–20 baz puan, bir kez).
