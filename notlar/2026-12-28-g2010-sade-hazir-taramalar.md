# G-2010 · Tarayıcının hazır taramalarını sadeleştir

99 hazır koşul teknik adlarla ve gösterge türüne göre duruyordu. Artık ilk ekranda 6 amaç grubunda 15 tarama var; kalan 84 koşul
ve eski örneklerden gelen bir birleşik tarama, kapalı "Gelişmiş" altında eski beş teknik grubunda. Ad sonucu anlatır, altındaki
açıklama teknik karşılığıdır. Taramaya basınca varsayılan sayılarla seçili listede hemen çalışır ve önceki koşulların yerini alır.
"Düzenle" taramayı başlatmadan koşul kutucuğuna koyar. "+ Koşul" aynı listeyi açar ama basılanı yanına ekler.

Kimlik, formül, varsayılan sayı ve kaynak notu değişmedi: `tests/fixtures/tarama_kosullari.json` önceki hâlin kaydıdır.

## Karar: gruplar
Kullanıcının taslağındaki altı amaç aynen kaldı; ad → grup tablosunu kod yazılmadan önce onayladı. "Gelişmiş" amaca göre
bölünmedi: orada teknik terimi bilen arar, eski başlıklar (Ortalamalar, Göstergeler…) onun aradığı yerdir.

## Karar: ilk ekrana hangileri girer
Ölçüt, adın tek başına anlaşılması ve taramanın çoğu gün sonuç vermesi. BIST30, DAX40 ve NASDAQ100'de son 20 günde denendi:
"20 günün zirvesi/dibi" 14–20 gün, altın kesişim 13–18 gün boştu, bu yüzden Gelişmiş'te. "Trendde ama geri çekilmiş" örneği
BIST30'da 19 gün boştu; silinmedi, "Göstergeler" altına taşındı. Satış büyümesi DAX40'ta her gün boş ama adı en anlaşılır
olanlardan: ilk ekranda kaldı.

## Karar: ad ve açıklama nerede durur
`scan/preset_names.py`. Açıklama varsayılan sayıyı yazar: `presets.py`de varsayılan değişirse açıklama da elle değişir. Kutucukta
açıklama yerine sade ad + sayısız teknik ad + sayı kutusu görünür; sayı varsayılandan ayrılınca sade ad kalkar, teknik ad kalır
(ör. "Son 20 günün en yükseğinde", 100 güne çevrilince yanlış olurdu). Yapay zekâ bağlantısındaki koşul araması
sade adı, açıklamayı ve teknik adı arar; eski sözcükler bulunmaya devam eder.

"Örnekler" düğmesi kalktı: altı örneğin beşi zaten hazır koşuldu.
