# G-1657, G-1658 · Şirketle ilgili magazin haberi kalır

Depo sahibinin isteği: magazin elensin ama şirketle ilgili olan (yönetici skandalı, marka yüzü, boykot) kalsın, çünkü
hisseyi sert oynatabiliyor.

- Ölçüm (gizli kayıt, 13–26.12.2026, 17.827 satır): ön filtre 10 magazin başlığı elemiş, hiçbiri şirketle ilgili değil.
  Asıl kayıp modelin "önemsiz" kararındaydı: anahtar kelimeyle bulunup elle okunan 505 önemsiz başlığın yaklaşık 25'i
  şirketle ilgili magazindi (günde kabaca 2; kelimeye takılmayan başlık sayılmadı, gerçek sayı daha yüksek olabilir).
- Ön filtre: magazin bölümü elenmez, modele gider; yalnız dizi ve yayın akışı listeleri elenir. Gişe haberleri de modele
  gider. Yaşam, kültür ve spor bölümlerinde `koru` kalıpları (`ceo`, `boykot*`, `sirket*`, `sued` …). Aynı kayıtta elenen
  668 başlık 655'e iner: modele günde yaklaşık 1 başlık fazla gider.
- İstem 6: şirketle ilgili magazin önemlidir, şirketle ilgisi olmayan magazin önemsizdir. Tür kuralları değişmedi.

## Karar: istem 5'in etiketleri geçerli kalır
İstem sürümü artınca son 45 günün bütün satırları yeniden sorulurdu. `KEPT_VERSIONS` içindeki sürümün satırları ve
gönderilmiş batch işleri geçerli sayılır, yeniden sorulmaz; satır, cevabı veren istemin sürümünü taşır. İleride istem tür
kurallarını değiştirirse eski sürüm bu listeden çıkarılmalıdır.

## Karar: tür ölçümü Standart katmanda
Tür doğruluğu kuralı (G-817: yeni istem en az eskisi kadar doğru olmalı) sağlandı: istem 6, 300 başlıkta 265 doğru (istem 5:
262; fark tesadüf payı içindedir). Ölçüm Flex katmanında üç kez süresinde bitmedi; `accuracy.py` artık Standart katmanda ve
tek modelle sorar (ölçüm yaklaşık 0,09 $, 2 dakika).

## Kalan
Yeni istemin önem kararı ölçülmedi: test seti yalnız türü sınar. Kontrol yolu: önemsiz çıkan başlık bir tarama boyunca
bekleyen satır olarak kayıt dalında durur; ardışık iki kayıt gönderimi karşılaştırılınca silinen başlıklar okunur.
