# Eski veri etiketi yalnız değişen hesaptan geçen sonuçlara konur; borsası geciken sektör tahmini yazılmaz

#848'in inceleme notları (G-2270, G-2274, G-2275 ve G-2278'in devamı):
- Kodun kendi işlem zamanı (`zaman="acilis"` gibi), emri ya da katmanı varsa, ya da risk penceresi gün içi emir kullanıyorsa test günün
  adımlarında ölçülür; "ertesi açılış" düzeltmeleri onu değiştirmedi. Artık "eski veri" denmez ve hazır kalıp boşuna yeniden denenmez.
  Saatlik araştırma da aynı.
- `g.haftalik.momentum_12_1(100, 10) + g.momentum_12_1()` artık etiketlenmez: iki çağrının da hesabı değişmedi.
- Sektör fiyatları borsanın son kapanışından yeniyse Nedensellik tahmini kaydedilmez. Yoksa yazılırken bilinen hareket sonuca girerdi.

## Kalan
- Başka paraya çevrilen testte taşınan açığa satışın payı kur farkını bilmiyor. Ölçüm (rastgele fiyat, 40 deneme, 750 gün; doğru değer = yerel
  sonuç × kur): endeks ve emtiada ortalama %0,8 sapma. Hissede teminat kur farkını hiç kazanmıyor (G-1038 yalnız faizi kararlaştırmıştı):
  ortalama %37-39. Kural kararı bekliyor.
- Kayıttaki ilk tahminler (`seen` yok) yazıldıkları günün kapanışından ölçülür; ipucu metni bunu ayrıca yazmaz.
