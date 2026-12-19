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

## 2. Bildirim (Telegram)

1. Telegram'da `@BotFather` ile konuş → `/newbot` → bota bir ad ve kullanıcı adı ver → BotFather'ın verdiği anahtarı
   kopyala.
2. Yeni bota bir mesaj yaz ("merhaba"): bot sana ancak sen ona yazdıktan sonra mesaj gönderebilir.
3. Sohbet numarası: tarayıcıda `https://api.telegram.org/bot<anahtar>/getUpdates` adresini aç; cevaptaki
   `"chat":{"id": ...}` sayısı sohbet numarasıdır.
4. `vela` → Settings → Secrets and variables → Actions → New repository secret: `TELEGRAM_BOT_TOKEN` (1. adımdaki
   anahtar) ve `TELEGRAM_CHAT_ID` (3. adımdaki sayı).
5. Deneme: `vela` → Actions → Veri tetikleyicisi → Run workflow → "Bildirim kanalını dene" işaretli. Telegram'a
   "deneme bildirimi" gelmeli; gelmezse iş kırmızı biter.

Bu iki gizli değişken yoksa gözcü yine çalışır: kesintide sadece kayıt (issue) açılır ve GitHub'ın kendi bildirimi
gelir.

## 3. Bilinen sınırlar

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
