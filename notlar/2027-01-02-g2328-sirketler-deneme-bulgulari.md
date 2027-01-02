# G-2328 · Şirketler denemesinde çıkanlar (0.1.1)

Kaynak: gerçek veriyle deneme, U-1…U-3.

- **U-2, Toyota F/K ve PD/DD ilk açılışta boş:** süresi geçmiş kayıt fiyatlı oranları boş ve `stale: true` ile gelir, yenisi
  arka planda iner. Finansallar sayfası yeniden soruyordu, Şirketler sormuyordu. Şimdi aynı aralıklarla (5, 10, 20, 40 sn) soruyor.
- **U-1, program iz bırakmadan kapandı:** kodda programı bilerek kapatan bir yol yok. Olası iki zayıflık bulundu:
  puanlama 503 hissenin bütün geçmişini birlikte bellekte tutuyordu (10.000 mumluk yapay listede 944 MB); artık son 500 mum
  kalıyor (84 MB), oranlar yine bütün geçmişle hesaplanıyor. İkincisi, çökmeyle pencere kapatma günlükte ayırt edilemiyordu:
  artık pencere kapanınca satır yazılır, kütüphane çökmesi de yerini yazar (`faulthandler`). O günkü kapanmanın nedeni
  kanıtlanmadı.
- **U-3, F/K 10,51 ile 9,91:** ikisi de son 12 ayın kârı. Yahoo'nun hazır oranı yıl içindeki ortalama pay sayısına, grafik
  son bilançodaki pay sayısına böler. Toyota: 3.627 × 11,778 mlr pay ÷ 4.311 mlr yen = 9,91. Tek tanıma geçmek ürün kuralı
  olduğu için kod değişmedi, Yağız'a soruldu.
