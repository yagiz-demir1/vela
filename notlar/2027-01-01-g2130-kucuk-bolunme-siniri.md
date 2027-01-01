# G-2130 eki · Küçük bölünme ile temettünün ayrılamadığı yer

%2–15 arası bir basamak 25/22 gibi tam bir orana denk gelirse bölünme sayılır. Tam %5, %8 ya da %12 nakit temettü de bu orana
denk gelir ve tek başına fiyattan ayırt edilemez. BIST dışında 2003–Kasım 2024: 2.328 basamağın 27'si (%1,2) denk geldi, birkaçı
gerçek bölünme ya da ayrılma. Yanlış sayılan her temettüde o günden önceki işlem tutarı en çok %13, kayma (küp kök) en çok ~%5 sapar.

## Karar: kural kalır
Kaldırılırsa BIST'in küçük bedelsizleri yanlış okunur. Sınır `test_liquidity_cost.py` içinde beklenen hata (xfail) olarak duruyor:
bağımsız bölünme verisi eklenirse test bunu haber verir. Tam %15 sınırındaki kat artık iki kez sayılmaz.
