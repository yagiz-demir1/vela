# G-1540, G-1541, G-1542 · Sürümlerde yalnız Velmast.exe

- G-1540: Yeni sürümler (ve Artifacts) programı yalnız `Velmast.exe` adıyla taşır; `Adiutorius.exe` ve `Vela.exe` kopyaları
  kalktı. Yayımlanmış eski sürümlerin dosyalarına dokunulmadı.
- G-1541: README, `windows_benioku.txt` ve sürüm açıklaması eski adlı programa ne yapılacağını söyler.
- G-1542: `.github/kontrol/ad_gecisi.py` artık şunu dener: gerçek Adiutorius yalnız `Velmast.exe` olan sürümü görür, bir şey
  indirmeden çalışır; indirilen `Velmast.exe` açılınca kayıtlar, yedekler ve kısayollar yeni ada geçer.

## Karar: eski adlı kopyalar yayımlanmaz
Sürüm sayfasında tek program görünsün diye. Bedeli: eski adla kurulu program kendi adındaki dosyayı bulamaz, güncelleme
bildirmez ve Ayarlar'da "güncel" der; kullanıcı `Velmast.exe`'yi bir kez elle indirir. Yayımlanmış eski programın kodu
değiştirilemediği için uyarı gösterilemez. Eski adlardan veri, kısayol ve klasör taşıyan kod kalır: elle geçiş onu kullanır.
