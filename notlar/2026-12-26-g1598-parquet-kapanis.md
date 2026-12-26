# G-1598 · Parquet okuyup hemen kapanan süreç takılmıyor

`test_web_app_starts_without_the_modules_left_out_of_the_program` GitHub'da bir kez "terminate called without an active exception" ile
düştü. Neden: `pd.read_parquet(yol)` dosyayı Python ile açıp pyarrow'a Python nesnesi verir; pyarrow'un okuma iş parçacığı o nesneyi
okuma bittikten az sonra bırakır. Program tam o anda kapanıyorsa Python 3.13 kapanışta takılıyor (yığın izinde görüldü); 3.12'deki
çökme büyük olasılıkla aynı nedenden, orada ayrıca denenmedi. Okunan ve yazılan veri bundan etkilenmiyordu.

Bütün okumalar artık `data/parquet_file.py` içindeki `read` işlevinden geçer: dosyayı pyarrow kendisi açar (`pa.OSFile`), iş bitince
kapatılır. Okuyup hemen kapanan 450 süreçte takılma: önce 21, sonra 0. Okuma hızı aynı ya da biraz daha iyi.

## Karar: dosyayı pyarrow açar, burada kapatılır
Elenen: `pre_buffer=False` (300 süreçte 1 takılma kaldı); `filesystem=LocalFileSystem()` (300'de 0, ama dosyanın ne zaman kapanacağı
belli değil: Windows'ta açık dosya değiştirilemez).
