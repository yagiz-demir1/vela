# G-1590 · Kapanışı günün aralığı dışında kalan mumlar ve ERBOS.IS

Hata taraması, veri paketinde 205 sembolde kapanışın günün en düşük–en yüksek aralığı dışında kaldığını buldu. Program bu mumları
okurken aralığı zaten genişletiyor (`data/quality.clean_prices`, `app.cleaned_daily`): 1.432 sembolde temizlikten önce 6.900 gün,
sonra 0 gün. Tarama hatalı günleri ham pakette saydı, sonuç ölçerken de aynı düzeltmeyi ikinci kez uyguladığı için fark görmedi.
Uygulamanın okuduğu yol artık testle korunuyor.

Aynı ölçüm ayrı bir hata gösterdi: ERBOS.IS'in 10.05.2000–28.05.2004 fiyatları eksiydi (Yahoo'nun temettü çarpanı eksi). Seri artık
31.05.2004'te başlar (`loader.FIRST_DAY`). Baştan başlayan test eskiden hata veriyordu; 2004 ortasından başlayan test ise eksi
fiyatlarla ısınan göstergeyi kullanıyordu (10/40 günlük ortalama, 2004-06–2012: +%447 yerine +%465).

## Karar: eksi yıllar onarılmaz, atılır
Mayıs 2002'de işlenmemiş bir bölünme de var (0,0145 → 0,0033) ve gün içi uçlar milyon kat büyük; doğru çarpan veriden çıkmıyor.

## Kalan
Eksi kapanışı olan öteki iki sembol gerçektir: CL=F (20.04.2020) ve ^IRX (Mart 2020).
