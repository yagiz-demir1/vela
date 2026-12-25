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
okuyamaz ve hata vermeden Yahoo'ya döner. Denetim: `docker exec kutu-$KISI head -c1 /kisi/depo/paket/icerik.json`.

## Kutuları açan görev (G-1327)

`kutu_ac.py` 20 saniyede bir kapının istek dosyalarına bakar; kişinin klasörünü ve kutusunu sınırlarıyla açar, kutuyu kapının ağına bağlar.
Kapıdan önce Supabase'de `003_site.sql` çalıştırılmış olmalı (`bulut/KURULUM.md`).

```bash
sudo install -d /opt/adiutorius/site
sudo install -m 644 bulut/site/kutu_ac.py bulut/site/docker-compose.ornek.yml /opt/adiutorius/site/
sudo install -m 644 bulut/site/kutu-ac.service bulut/site/kutu-ac.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now kutu-ac.timer
journalctl -u kutu-ac -n 20   # ne yaptı, neden açamadı
```

- Görev kök kullanıcıyla çalışır: `/opt/adiutorius/site` yalnız köke ait kalmalı, depo klasöründen çalıştırılmamalı.
- **En çok 8 kutu** (`MAX_BOXES`); duran kutu da yer tutar. Dokuzuncu kişi "Yer yok" sayfasını görür (`/srv/adiutorius/yer-yok`).
- **Yer açmak:** site izni kaldırılan kişinin kutusu kendiliğinden silinmez. Kayıtları klasöründe durur, izin dönerse kutu yeniden açılır:
  `docker network disconnect kutu-$KISI kapi; docker rm -f kutu-$KISI; docker network rm kutu-$KISI`
- **Site adresi** `https://app.velmast.com` değilse `/etc/adiutorius.env` dosyasına `ADRES=https://…` yazılır; kapı da aynı `ADRES` ile
  başlatılır. Adresler farklıysa kutu kapının ilettiği istekleri reddeder.
- **Yeni sürümden sonra** kutular eski imajla çalışmayı sürdürür; aşağıdaki `docker compose … up -d` onları yeniler.

## Elle açmak (görev çalışmıyorsa)

```bash
KISI=aaaaaaaa-0000-4000-8000-000000000001   # hesabın kimliği (uyeler tablosundaki `kullanici`, küçük harfle)
sudo install -d -o 10001 -g 10001 /srv/adiutorius/kisiler/$KISI /srv/adiutorius/kisiler/$KISI/depo /srv/adiutorius/kisiler/$KISI/depo/paket
KISI=$KISI docker compose -p kutu-$KISI -f bulut/site/docker-compose.ornek.yml up -d
docker network connect kutu-$KISI kapi   # kapı bu kutuya ulaşsın
```

`depo` klasörü önceden açılmalı: açılmazsa Docker onu kök kullanıcıyla açar, kutu fiyat yazamaz.

## Kapı (G-1315)

`python -m vela.gate`: tek adrese gelen kişiyi hesabıyla içeri alır ve yalnız `kutu-<hesap kimliği>` kutusuna iletir.

```bash
sudo install -d -m 700 /srv/adiutorius/gizli
sudo install -d -o 10002 -g 10002 -m 700 /srv/adiutorius/kapi
sudo install -d /srv/adiutorius/yer-yok
openssl rand -hex 32 | sudo install -o 10002 -g 10002 -m 400 /dev/stdin /srv/adiutorius/gizli/kapi_anahtari
docker network create --subnet 172.30.0.0/24 kapi
docker compose -p kapi -f bulut/site/kapi-compose.ornek.yml up -d
```

- **Tünel** `kapi` ağında sabit adresle (`--network kapi --ip 172.30.0.2`) çalışır ve `http://kapi:8080` adresine bağlanır; Host başlığını değiştirmez. Kapı yalnız bu
  adresten gelen isteği kabul eder (`VELA_KAPI_TUNEL`): kutular kapıya istek atamaz. `kapi` ağına başka bir şey bağlama.
- **Kapı yeniden kurulursa** kutu ağlarından kopar; kişi sayfayı açınca kutu açma görevi yeniden bağlar.
- **Hesap:** kapı girişte kişinin kutusunu da aynı hesaba bağlar (şifre değil, hesap jetonu gider). Kutu jetonu kişinin klasöründe
  saklar (`veri/oturum.json`, yalnız 10001 okur, şifresiz); sunucunun yedeğinde de bulunur.
- **Yeni kutu:** kapı `/srv/adiutorius/kapi/istek/<hesap kimliği>` adında boş dosya yazar. Kutuyu açan görev bu dosyayı işler ve siler.
  Dosya, kapalı kutu için de yazılır; görev ad biçimini (küçük harfli UUID) kendisi de denetler.
- **Site izni** Supabase'de `site_izni(kisi uuid) returns boolean` işleviyle, jetonsuz sorulur (yalnız evet ya da hayır döner).
  İşlev (`bulut/003_site.sql`) kurulana kadar kimse giremez.
- **Herkesi çıkarmak:** anahtar dosyasını yenile, kapıyı yeniden başlat. **Bir kişiyi çıkarmak:** site iznini kaldır, kapıyı yeniden
  başlat; başlatılmazsa en geç bir gün içinde çıkar. Şifre değişikliği açık oturumları kapatmaz.

## Bilinen sınırlar

- Giriş denemesi sınırı adresi `CF-Connecting-IP` başlığından okur; onu Cloudflare yazar. Bir hesaba bütün
  adreslerden 15 dakikada 100 yanlış şifre denenirse o hesabın girişi süre dolana kadar kapanır; açık oturumlar etkilenmez.
- Hesap sunucusu bütün girişleri sunucunun tek adresinden görür; kendi deneme sınırı herkes için ortaktır.
- Cloudflare bir isteğin cevabını en çok 125 saniye bekler. 25 saniyeyi aşan iş kutuda arka planda sürer ve sayfa sonucu
  sonradan alır (`src/vela/web/late_answer.py`, G-1345). Süren iş kutunun belleğindedir: kutu yeniden başlarsa iş kaybolur.
- Docker'ın varsayılan ayarı ~30 ağa yeter (kişi başına bir ağ). Daha çok kişi için `/etc/docker/daemon.json`'da
  `default-address-pools` genişletilir.
- Kişinin klasörünün boyutunu Docker sınırlamaz; 5 GB sınırı sunucuda (dosya sistemi kotası) kurulur.
