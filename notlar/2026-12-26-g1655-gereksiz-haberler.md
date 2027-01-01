# G-1655, G-1656 · Gereksiz haberler kaydedilmez

İki grup artık haber kaydına ve arşive yazılmaz: ön filtreye takılan başlık (spor, magazin, hava, yaşam, kültür) ve modelin
geçerli bir cevapla önemsiz dediği başlık. `headline_log.update(discard=True)`; gerçek taramada (`main`) hep açık.

- Ölçüm (gizli kayıt, 13–26.12.2026, 17.827 satır): filtreye takılan 674, önemsiz 11.809, önemli 5.217.
- Cevap batch'ten geldiği için yeni başlık önce "bekleyen" yazılır; cevap önemsizse kayıttan çıkar ve arşivin küçülme
  korumasına (`drops`) sayılır.
- Arşiv sürüme yüklenemezse kullanılan küçülme izni sonraki taramada geri gelir (`sent`); yoksa tek yükleme hatası
  arşivi durdururdu.
- Kaydedilmeyen başlık modele ikinci kez gitmez: anahtarı `haber-gorulen.csv`'dedir; dört günlük süre artık son
  tamamlanan taramadan sayılır, uzun kesinti listeyi unutturmaz.
- `on_filtre.csv`'ye `koru` alanı: bu kalıp geçen başlık elenmez (Hürmüz, petrol, uçuş iptali, Sportif A.Ş. …). Eski 674
  satırdan 6'sı böyle korunuyor.
- Tarama günlüğünde iki yeni sayı: `filtered`, `unimportant`.

## Karar: neyi kaydetmeye devam ediyoruz
Bu kuraldan önce sınıflanmış satırlar silinmez. Modelin cevap vermediği, iki cevabı uyuşmayan ("belirsiz") ve modelin
önemli dediği ama 40 sınırına takılan başlık kalır: model bunlara kesin önemsiz dememiştir.
Depo sahibine üç seçenek soruldu (kaydedip arşivde gizlemek, hiç kaydetmemek, olduğu gibi bırakmak); "hiç kaydetme" seçildi.
Bedeli: elle okunan 280 önemsiz başlığın kabaca dörtte biri piyasayla ilgiliydi; bunlar geri gelmez, tür listesi değişirse
yeniden sınıflanamaz.

## Karar: olay izleri
"En az 3 kuruluş yazdı" kuralı önemsiz başlıkları da sayıyordu (onlarsız 376 olay 322'ye inerdi). Bu yüzden çıkarılan
satırdan yalnız olay kimliği, kaynak ve gün `haber-olay-izleri.csv`'de 100 gün tutulur; başlık ve bağlantı tutulmaz.

## Karar: bozuk kural freni
En az 40 yeni başlığın %30'undan fazlası filtreye takılırsa (ölçülen en çok %14) o taramada elenenler eskisi gibi işaretli
saklanır ve iş kırmızı biter.

## Kalan
- `--filtre-olc` ve `--onem-olc` yalnız kayıttaki satırları görür; bu tarihten sonraki eleneni ölçemez.
- Arşivdeki günlük başlık sayısı bu tarihte düşer: haber azalması değil, kural değişikliğidir.
- Wikipedia kaydı değişmedi (elenen maddeler orada işaretli durur).
- Gizli deponun haber iş akışı yeni iz dosyasını da kaydetmelidir; kaydetmezse yalnız kuruluş sayısı eksik kalır.
