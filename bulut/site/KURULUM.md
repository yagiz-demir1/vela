# Site kipi: bir kişinin kutusu (G-1300)

`VELA_WEB_ADRESI` verilince program bir alan adının arkasında çalışır: yalnız o adresteki sayfadan gelen isteği kabul eder,
masaüstü işleri (yedek, klasör açma, güncelleme, elle yenileme) kapanır, arama motorlarına kapalıdır. Ayar yokken masaüstü
programı değişmez.

**Kutu giriş sormaz.** Kutuya ulaşan herkes o kişinin kayıtlarını görür. Bu yüzden port açılmaz; önündeki kapı kimliği denetler
ve isteği doğru kutuya, `Host` başlığını değiştirmeden iletir.

## Bir kez

```bash
docker build -f bulut/site/Dockerfile --build-arg SURUM="$(git log -1 --format='%H %cs')" -t adiutorius .
sudo install -d -o 10001 -g 10001 /srv/adiutorius/paket
```

Veri paketini kutular indirmez: sunucu her gece `/srv/adiutorius/paket` klasörünü yeniler. Veri deposunun anahtarı kutuya konmaz.
İndirme işi 10001 kullanıcısıyla çalışmalı: dosyalar yalnız sahibine açık yazılır (0600). Başka kullanıcıyla inerse kutu paketi
okuyamaz ve hata vermeden Yahoo'ya döner. Denetim: `docker exec kutu-u1 head -c1 /kisi/depo/paket/icerik.json`.

## Her kişi için

```bash
KISI=u1
sudo install -d -o 10001 -g 10001 /srv/adiutorius/kisiler/$KISI /srv/adiutorius/kisiler/$KISI/depo /srv/adiutorius/kisiler/$KISI/depo/paket
KISI=$KISI docker compose -p kutu-$KISI -f bulut/site/docker-compose.ornek.yml up -d
```

`depo` klasörü önceden açılmalı: açılmazsa Docker onu kök kullanıcıyla açar, kutu fiyat yazamaz.

## Bilinen sınırlar

- Cloudflare bir isteğin cevabını en çok 125 saniye bekler. 25 saniyeyi aşan iş kutuda arka planda sürer ve sayfa sonucu
  sonradan alır (`src/vela/web/late_answer.py`, G-1345). Süren iş kutunun belleğindedir: kutu yeniden başlarsa iş kaybolur.
- Docker'ın varsayılan ayarı ~30 ağa yeter (kişi başına bir ağ). Daha çok kişi için `/etc/docker/daemon.json`'da
  `default-address-pools` genişletilir.
- Kişinin klasörünün boyutunu Docker sınırlamaz; 5 GB sınırı sunucuda (dosya sistemi kotası) kurulur.
