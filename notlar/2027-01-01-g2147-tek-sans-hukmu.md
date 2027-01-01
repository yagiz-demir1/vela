# G-2147 · Sonuç geçmişinde tek şans hükmü

Ekrandan yapılan testin raporundaki "Şans testi" satırı deflated Sharpe'ın 0,95 sınırını okuyordu; atölye kayıtlarında aynı
ad Romano-Wolf testiydi. Artık ikisi de aynı testi okur (`research/chance.py`): tek ve toplu testin şans numarası kayda
yazılır, kayıt açılınca p o ana kadarki bütün denemelerle yeniden okunur.

## Karar: deflated Sharpe bilgidir, hüküm vermez
Test notlarında ve karşılaştırmada kendi adıyla kalır; "gerçek olma olasılığı" ve "şanstan ayırt edilebiliyor" denmez. Gerekçe:
yıllık Sharpe'ı 1,0 olan gömülü avantajı Romano-Wolf %94, deflated Sharpe %0 bulmuştu (G-885 ölçümü).

## Kalan
Bu değişiklikten önceki ekran testlerinde şans numarası yok: satır "ölçülmemiş" yazar, test yeniden yapılınca dolar.
