# Site kipi: bir kişinin kutusu (G-1300)

`VELA_WEB_ADRESI` verilince program bir alan adının arkasında çalışır: yalnız o adresteki sayfadan gelen isteği kabul eder,
masaüstü işleri (yedek, klasör açma, güncelleme, elle yenileme) kapanır, arama motorlarına kapalıdır. Ayar yokken masaüstü
programı değişmez.

**Kutu giriş sormaz.** Kutuya ulaşan herkes o kişinin kayıtlarını görür. Bu yüzden port açılmaz; önündeki kapı kimliği denetler
ve isteği doğru kutuya, `Host` başlığını değiştirmeden iletir.

## Kiralık sunucuyu kurmak (G-1353)

Temiz Ubuntu 24.04, en az 8 GB bellek ve 75 GB disk. Betik her şeyi kurar; yeniden çalıştırmak zararsızdır. Aşağıdaki öteki bölümler
betiğin yaptıklarını açıklar, elle yapılmaları gerekmez.

1. **SSH anahtarı** (kendi bilgisayarında, bir kez; Windows PowerShell). Sunucu kiralanırken bu anahtar verilir ya da sonra eklenir:
   ```
   ssh-keygen -t ed25519
   type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh ubuntu@SUNUCU "mkdir -p .ssh; cat >> .ssh/authorized_keys"
   ```
   Anahtar yoksa betik şifreyle girişi kapatmaz ve uyarır.
2. **Kurulum** (sunucuda, 5-15 dakika):
   ```bash
   sudo git clone <deponun adresi> /opt/adiutorius/depo
   sudo bash /opt/adiutorius/depo/bulut/site/kur.sh
   ```
3. **Tünel:** Cloudflare paneli → Zero Trust → Networks → Tunnels → yeni tünel (Cloudflared, Docker). Adres `app.velmast.com`, hizmet
   `http://kapi:8080`. Panelin verdiği anahtar: `sudo bash /opt/adiutorius/depo/bulut/site/kur.sh anahtar tunel`
4. **Veri:** yalnız veri deposunu okuyabilen GitHub anahtarı (Contents: Read-only):
   `sudo bash /opt/adiutorius/depo/bulut/site/kur.sh anahtar veri`
5. **Site izni:** Supabase'de `003_site.sql` (`bulut/KURULUM.md`).
6. **Denetim:** `sudo bash /opt/adiutorius/depo/bulut/site/kur.sh kontrol`; her satır "tamam" olmalı.

Anahtarlar sorulurken ekranda görünmez, yalnız kökün açabildiği `/srv/adiutorius/gizli` klasörüne yazılır. Sohbete, depoya ya da
komut satırına yazılmaz.

### Kendiliğinden çalışan işler

| İş | Ne zaman (UTC) | Ne yapar |
|---|---|---|
| `kutu-ac.timer` | 20 saniyede bir | Bekleyen kişinin diskini ve kutusunu açar |
| `veri-paketi.timer` | 3 saatte bir | Değişen veri dosyalarını indirir |
| `gece-bakimi.timer` | 02:30 | Son sürümü hazırlayıp dener, kapıyı yeniler, her kutuyu yedekleyip yeni sürümle açar (~10 sn kapalı kalır) |
| `unattended-upgrades` | günlük | Ubuntu güvenlik güncellemeleri; gerekirse 05:00'te sunucu yeniden başlar |

- **İşlemciyi kullanan kutu** (çalışan test) kesilmez: 20 dakikada bir yeniden bakılır, bütün gece çalışırsa ertesi geceye kalır (yedeği
  de). Karar 40 saniyede beş ölçümle verilir; o sırada yalnız veri bekleyen bir test kesilebilir.
- **Bozuk sürüm:** kutusu ya da kapısı açılmayan imaj kullanılmaz. Gerçek kayıtlarla kapı ya da ilk iki kutu açılmazsa eski imaja dönülür.
- **Belirli bir sürümde kalmak ya da eskiye dönmek:** `/etc/adiutorius.env` dosyasına `SURUM=v2026.12.24-…` yaz, sonra
  `sudo systemctl start gece-bakimi`. Satır silinince yeniden son sürüme geçer.
- **Sunucu dosyaları** (`kutu_ac.py`, `gece.py`, compose dosyaları) kök yetkisiyle çalıştığı için kendiliğinden güncellenmez; değişmişse
  `journalctl -u gece-bakimi` söyler; önce farka bakılır, sonra `kur.sh` yeniden çalıştırılır.
- **Kurulan sürüm** hep ana daldadır; `SURUM=` ile yazılan da. Taban imajı, yeni sürüm çıkmasa da haftada bir yenilenir.

### Kişinin diski (G-1350)

Her kişinin klasörü 5 GB'lık ayrı bir disk dosyasıdır (`/srv/adiutorius/diskler/<kimlik>.img`); yeri baştan ayrılır. Dolduran yalnız
kendi kutusunu doldurur. Sunucuda disk açıldıktan sonra 10 GB boş kalmıyorsa yeni kişi "Yer yok" sayfasını görür. 8 kişi 40 GB tutar.
Disk bağlı değilken kutu hiç başlamaz: boş kayıtlarla açılmaz.

### Yedek ve geri yükleme

Her gece `/srv/adiutorius/yedekler/<gün>/<kimlik>.tar.gz`, 7 gün; fiyat verisi girmez (yeniden iner). Yer azsa en
eskiler önce silinir, her kişinin son yedeği kalır; yine yer yoksa yedek alınmaz ve günlüğe yazılır. **Aynı sunucudadır:** sunucu
giderse yedek de gider; sağlayıcının kendi yedeği de açılmalı. Geri yükleme:

```bash
sudo docker stop kutu-$KISI
cd /srv/adiutorius/kisiler/$KISI && sudo find . -mindepth 1 -maxdepth 1 ! -name depo ! -name fiyatlar -exec rm -rf {} +   # geri alınamaz
sudo tar --extract --gzip --numeric-owner --same-permissions --file /srv/adiutorius/yedekler/$GUN/$KISI.tar.gz --directory /srv/adiutorius/kisiler/$KISI
sudo docker start kutu-$KISI
```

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
- **Yeni sürümden sonra** kutular eski imajla çalışmayı sürdürür; gece bakımı onları yeniler.
- **Kişinin kayıtlarını silmek** (geri alınamaz): kutu silindikten sonra
  `umount /srv/adiutorius/kisiler/$KISI; rm /srv/adiutorius/diskler/$KISI.img /srv/adiutorius/yedekler/*/$KISI.tar.gz`

## Elle açmak (görev çalışmıyorsa)

```bash
KISI=aaaaaaaa-0000-4000-8000-000000000001   # hesabın kimliği (uyeler tablosundaki `kullanici`, küçük harfle)
sudo touch /srv/adiutorius/kapi/istek/$KISI && sudo python3 -I /opt/adiutorius/site/kutu_ac.py   # diski de açar; olmazsa:
KISI=$KISI docker compose -p kutu-$KISI -f bulut/site/docker-compose.ornek.yml up -d
docker network connect kutu-$KISI kapi   # kapı bu kutuya ulaşsın
```

İkinci yol yalnız kişinin diski bağlıysa çalışır (`mount | grep $KISI`).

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
- Kutular internete çıkabilir (fiyat kaynağı için); sunucunun kendisine, birbirlerine ve sağlayıcının iç bilgi adresine ulaşamazlar.
- `cloudflared` sürümü `tunel-compose.ornek.yml`de sabittir; yükseltmek için depoda değişir, `kur.sh` yeniden çalıştırılır.
- Gece bakımı hata verirse kimseye haber gitmez; `kur.sh kontrol` gösterir.
