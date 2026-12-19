# Dış zamanlayıcı ve tarama gözcüsü (G-820)

Yağız'ın isteği (18.12): haber işi GitHub dışındaki ücretsiz bir zamanlayıcıdan da başlatılabilsin; anahtar en dar
yetkide olsun; 6 saattir tamamlanmış tarama yoksa bildirim gelsin. Bu belge kurulum adımlarını ve anahtarların
yetkisini yazar. **Hiçbir anahtar depoya, sohbete ya da bir dosyaya yazılmaz**: sadece aşağıda adı geçen yerlere
yapıştırılır.

## Nasıl çalışır

1. Haber taraması gizli `vela-veri` deposundadır (`haber-olaylari.yml`). Onu, herkese açık `vela` deposundaki
   **Veri tetikleyicisi** işi (`veri-tetik.yml`, `.github/kontrol/veri_tetik.py`) başlatır: son başlangıçtan 230 dakika
   geçtiyse. Tetikleyiciyi GitHub'ın saati 10 dakikada bir çalıştırır; bu saat zaman zaman atlar.
2. Dış zamanlayıcı ikinci saattir: taramayı değil **tetikleyiciyi** başlatır. Böylece vade kuralı tek yerde kalır (iki
   saat aynı taramayı iki kez başlatmaz; tetikleyicinin çalışmaları sıraya girer) ve dışarıda duran anahtar gizli
   depoya hiç erişemez.
3. Tetikleyici her çalışmasında **tarama gözcüsünü** de çalıştırır (`.github/kontrol/tarama_gozcu.py`): son tamamlanan
   tarama 6 saatten eskiyse bildirim gönderir ve `vela` deposunda "Haber taraması 6 saattir tamamlanmadı" başlıklı bir
   kayıt (issue) açar. Kayıt açık kaldıkça aynı kesinti için yeniden bildirim gitmez; tarama dönünce kayıt kapanır ve
   bir kez "yeniden tamamlandı" bildirimi gelir.

## 1. Dış zamanlayıcı (cron-job.org)

Bu kurulum 11.12'den beri çalışıyor: cron-job.org'daki iş tetikleyiciyi 15 dakikada bir başlatır (karar:
`KARARLAR_ARSIV.md`, "2026-12-11 · … zamanlanmış işler dış saatle başlar"). Aşağıdaki adımlar süresi dolan anahtarı
yenilemek ya da işi yeniden kurmak içindir.

### 1a. Anahtar (GitHub)

1. GitHub → sağ üstte profil → Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token.
2. Token name: `cron-job-veri-tetik`. Expiration: en çok 1 yıl; bitiş gününü takvime yaz.
3. Repository access: Only select repositories → sadece `yagiz-demir1/vela`.
4. Permissions → Repository permissions → **Actions: Read and write**. Başka hiçbir izin verilmez.
5. Generate token → anahtarı kopyala (bir daha gösterilmez).

Bu anahtarın yetkisi: sadece `vela` deposunda iş akışı başlatmak, durdurmak, yeniden çalıştırmak ve çalışma
günlüklerini okumak. Kod, sürüm dosyaları, gizli değişkenler ve `vela-veri` deposu bu anahtarla okunamaz ve
değiştirilemez. GitHub bir anahtarı tek bir iş akışıyla sınırlayamıyor; verilebilen en dar yetki budur (kaynak: GitHub
REST belgesi, "Create a workflow dispatch event": "Actions" repository permissions (write)).

### 1b. İş (cron-job.org)

1. cron-job.org'da hesap aç (ücretsiz) → Create cronjob.
2. Title: `Vela veri tetikleyicisi`.
3. URL: `https://api.github.com/repos/yagiz-demir1/vela/actions/workflows/veri-tetik.yml/dispatches`
4. Zamanlama: 15 dakikada bir.
5. Gelişmiş ayarlar: istek yöntemi **POST**; başlıklar (headers):
   - `Authorization`: `Bearer ` + 1a'daki anahtar
   - `Accept`: `application/vnd.github+json`
   - `Content-Type`: `application/json`

   İstek gövdesi (request body): `{"ref":"main"}`
6. Bildirimler: "iş başarısız olursa e-posta" ve "iş kapatılırsa e-posta" açık olsun (anahtarın süresi dolunca istek
   reddedilir; cron-job.org art arda 25 hatadan sonra işi kapatır).
7. Kaydet → "Test run". Beklenen cevap 2xx; `vela` → Actions → Veri tetikleyicisi'nde olayı `workflow_dispatch` olan yeni
   bir çalışma görünür.

## 2. Bildirim (e-posta, kendi posta hesabın)

Yağız'ın seçimi (19.12): uyarı kendi posta hesabından e-posta olarak gelir. Gözcü, hesabın gönderen sunucusuna
(SMTP) şifreli bağlantıyla girer ve postayı o hesaptan gönderir.

1. Posta hesabında bir **uygulama şifresi** aç (hesabın asıl şifresi kullanılmaz). Gmail'de: Google hesabında 2 adımlı
   doğrulama açık olmalı → `https://myaccount.google.com/apppasswords` → bir ad ver (`vela gozcu`) → çıkan 16 haneli
   şifreyi kopyala (bir daha gösterilmez).
2. `vela` → Settings → Secrets and variables → Actions → New repository secret; üç değer:
   - `POSTA_SUNUCU`: hesabın gönderen sunucusu. Gmail'de `smtp.gmail.com`. Sadece ad yazılırsa kapı 465'tir (bağlantı
     baştan şifreli). Sağlayıcı 587 istiyorsa `sunucu:587` yazılır (bağlantı STARTTLS ile şifrelenir).
   - `POSTA_ADRES`: posta adresin (giriş adı ve gönderen).
   - `POSTA_SIFRE`: 1. adımdaki uygulama şifresi, boşluksuz.
3. İsteğe bağlı dördüncü değer `POSTA_ALICI`: uyarının gideceği adres. Yazılmazsa posta `POSTA_ADRES`'e, yani hesabın
   kendisine gider.
4. Deneme: `vela` → Actions → Veri tetikleyicisi → Run workflow → "Bildirim kanalını dene" işaretli. Gelen kutusuna
   konusu "Vela: Tarama gözcüsü deneme bildirimi" ile başlayan bir posta gelmeli; gelmezse iş kırmızı biter.

İlk üç gizli değişkenden biri yoksa gözcü yine çalışır: kesintide sadece kayıt (issue) açılır ve GitHub'ın kendi
bildirimi gelir.

Uygulama şifresinin yetkisi dar değildir: o şifreyi bilen, hesabın postasını okuyabilir ve o hesaptan posta
gönderebilir. Bu yüzden sadece yukarıdaki gizli değişkene yazılır; GitHub gizli değişkeni günlükte göstermez ve
çatallardan (fork) gelen önerilere vermez. Asıl hesabın şifresi hiç kullanılmasın istenirse sadece bu iş için ayrı
bir posta hesabı açılır: `POSTA_ADRES` ve `POSTA_SIFRE` o hesabın, `POSTA_ALICI` asıl adresin olur.

Gmail'e özgü notlar (kaynak: Google Hesap Yardımı, "Sign in with app passwords"; Google for Developers, "IMAP, POP,
and SMTP"): iş ya da okul hesabında, Gelişmiş Koruma açıkken ya da 2 adımlı doğrulama sadece güvenlik anahtarıyla
kuruluysa uygulama şifresi seçeneği çıkmaz. Google hesap şifresi değişince uygulama şifreleri iptal olur: gözcü
postayı gönderemez, iş kırmızı biter; yeni uygulama şifresi açılıp `POSTA_SIFRE` yenilenir.

## 3. Bilinen sınırlar

- Posta gönderilemiyorsa (şifre iptal oldu, sunucu reddetti) kesinti "bildirildi" sayılmaz: iş kırmızı biter ve her
  turda yeniden denenir; kayıt (issue) ancak posta gittikten sonra açılır. Bu sırada tek işaret işin kırmızı sonucudur.
- GitHub Actions tümüyle çalışmıyorsa gözcü de çalışmaz. O durumda tek işaret cron-job.org'un "başarısız istek"
  e-postasıdır (istek reddedilirse).
- 1a'daki anahtarın süresi dolunca dış saat durur; GitHub'ın kendi zamanlaması sürer. Yeni anahtar üretilip
  cron-job.org'daki başlığa yazılır.
- Tetikleyicinin kendi anahtarı (`VELA_VERI_TETIK`, `vela` deposunun gizli değişkeni) biterse taramalar başlamaz ve
  gözcü de tarama işini okuyamaz. Gözcü bunu "yetki hatası" olarak aynı kuralla bir kez bildirir; anahtar yenilenince
  kayıt kapanır.
- `vela` herkese açık olduğu için aynı başlıklı kaydı herkes açabilir. Gözcü sadece kendi açtığı kaydı (yazarı
  `github-actions[bot]`) sayar.
- Gözcü taramanın "Kaydet" adımına bakar (`tarama_gozcu.DONE_STEP`). `vela-veri`'deki iş akışında bu adımın adı
  değişirse gözcü yanlış alarm verir; iki yer birlikte değişmelidir.
- Tarama anahtar ya da model yüzünden kırmızı bitse de kayıt yazıldıysa tamamlanmış sayılır (akışlar okundu, başlıklar
  bekliyor). Bu durum gözcünün değil tarama işinin kendi kırmızı sonucunun konusudur.
