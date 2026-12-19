"""Tarama gözcüsü (G-820, Yağız 18.12: "6 saattir tamamlanmış tarama yoksa bildirim gelsin").

Haber taraması gizli `vela-veri` deposunda 4 saatte bir çalışır (`haber-olaylari.yml`; veri tetikleyicisi başlatır).
Bu betik tetikleyiciyle aynı işte, herkese açık depoda 10 dakikada bir çalışır (dakika ücretsiz) ve son tamamlanan
taramanın zamanına bakar:

- Tamamlanan tarama = kayıt dalına yazma adımı (`DONE_STEP`) başarıyla biten çalışma. İşin rengi ölçü değildir:
  model kullanılamıyorken tarama akışları okur, başlıkları bekleyen olarak kaydeder ve iş kırmızı biter (tarama
  tamamdır); "dene" çalışması yeşil biter ama tarama değildir.
- Son tamamlanan tarama `LIMIT_HOURS` saatten eskiyse bildirim gönderilir ve bu depoda bir kayıt (issue,
  `ISSUE_TITLE`) açılır. Açık kayıt "bu kesinti bildirildi" demektir: aynı kesinti için yeniden gönderilmez.
  Tarama yeniden tamamlanınca kayıt kapatılır ve bir kez "düzeldi" bildirimi gider; sonraki kesinti yeniden bildirilir.
- Bildirim kanalı e-postadır (Yağız 19.12, kart: "E-posta (kendi posta hesabın)"): posta, hesabın kendi sunucusundan
  uygulama şifresiyle gönderilir (`posta`); bağlantı her zaman şifrelidir.
- Bildirim önce gönderilir, kayıt sonra açılır: gönderilemeyen bildirim "bildirildi" sayılmaz, iş kırmızı biter ve
  sonraki tur yeniden dener. Bildirim kanalı tanımlı değilse açılan kayıt tek bildirimdir (GitHub bildirimi).
- Depo herkese açıktır: aynı başlıklı kaydı herkes açabilir. Sadece işin kendi açtığı kayıt (`ISSUE_AUTHOR`) kesinti
  durumu sayılır; yabancı bir kayıt uyarıyı susturamaz, sahte "düzeldi" bildirimi de üretemez.
- Tarama deposu yetki hatasıyla (`DENIED`) okunamıyorsa tetikleyicinin anahtarı bitmiştir ve taramalar da başlamaz:
  bu da bir kesintidir ve aynı kuralla bir kez bildirilir. Geçici okuma hatasında karar verilmez, sonraki tur bakar.
- Gizli depodan veri okunmaz: sadece çalışmaların durumu (Actions API). Bildirim metninde zamandan başka bilgi yoktur.

Gizli değişkenler (bu depoda, Settings → Secrets and variables → Actions): `VELA_VERI_TETIK` (tetikleyicinin
kullandığı token: sadece vela-veri'de "Actions" izni); bildirim için `POSTA_SUNUCU` (gönderen sunucu, ör.
`smtp.ornek.com` ya da `smtp.ornek.com:587`), `POSTA_ADRES` (giriş adı ve gönderen adres), `POSTA_SIFRE` (uygulama
şifresi) ve isteğe bağlı `POSTA_ALICI` (yazılmazsa posta gönderen adrese gider). İlk üçü yoksa sadece kayıt açılır.
Bu depodaki kayıtlar işin kendi `GITHUB_TOKEN`'ıyla (`issues: write`) açılır ve kapatılır.
Kurulum adımları ve dış zamanlayıcı: `.github/kontrol/DIS_ZAMANLAYICI.md`.
"""

from __future__ import annotations

import os
import smtplib
import ssl
import sys
import urllib.error
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import veri_tetik

WORKFLOW = "haber-olaylari.yml"
DONE_STEP = "Kaydet"  # vela-veri/.github/workflows/haber-olaylari.yml: kayıt dalına yazan adımın adı
LIMIT_HOURS = 6  # tarama 230 dakikada bir başlar: bir tarama atlanınca ara ~8 saate çıkar, sınır aşılır
RUNS = 10  # bakılan en yeni çalışma sayısı
ISSUE_TITLE = "Haber taraması 6 saattir tamamlanmadı"
ISSUE_AUTHOR = "github-actions[bot]"  # depo herkese açık: sadece işin kendi açtığı kayıt kesinti durumu sayılır
DENIED = (401, 403, 404)  # tarama deposu bu cevaplarla okunamıyorsa anahtar bitmiştir: taramalar da başlamaz
ENV_DATA = veri_tetik.ENV_TOKEN
ENV_OWN = "GITHUB_TOKEN"
ENV_TRY = "GOZCU_DENEME"  # "1": sadece deneme bildirimi gönderilir (kurulum)
ENV_MAIL = ("POSTA_SUNUCU", "POSTA_ADRES", "POSTA_SIFRE", "POSTA_ALICI")  # sonuncusu isteğe bağlı
SSL_PORT = 465  # bağlantı baştan şifreli; sunucu ayarında başka kapı yazılırsa (587) şifreleme STARTTLS ile açılır
SUBJECT = "Vela: "  # konu = bu önek + bildirimin ilk cümlesi

Send = Callable[[str], None]


def last_completed(api: veri_tetik.Api, repo: str = veri_tetik.REPO) -> datetime | None:
    """En yeni tamamlanan taramanın bitiş zamanı; bakılan `RUNS` çalışmanın hiçbiri tamamlanmadıysa None."""
    runs = api("GET", f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page={RUNS}").get("workflow_runs") or []
    for run in runs:  # en yeni üstte; sonuca bakılmaz: kayıttan sonraki adımda kesilen çalışma da taramadır
        if run.get("status") != "completed":
            continue
        for job in api("GET", f"repos/{repo}/actions/runs/{run['id']}/jobs").get("jobs") or []:
            for step in job.get("steps") or []:
                if step.get("name") == DONE_STEP and step.get("conclusion") == "success":
                    return veri_tetik._parse(step.get("completed_at") or run.get("updated_at"))
    return None


def message(done: datetime | None, now: datetime, denied: int = 0) -> str:
    where = "Bakılacak yer: vela-veri → Actions → Haber olay kaydı."
    if denied:
        return (f"Tarama gözcüsü tarama işini okuyamıyor (yetki hatası {denied}): {ENV_DATA} anahtarının süresi dolmuş "
                "olabilir; tetikleyici de taramayı başlatamaz. Bakılacak yer: vela → Actions → Veri tetikleyicisi.")
    if done is None:
        return f"Haber taraması: son {RUNS} çalışmanın hiçbiri tamamlanmadı. {where}"
    hours = int((now - done) / timedelta(hours=1))
    return (f"Haber taraması {hours} saattir tamamlanmadı (sınır {LIMIT_HOURS} saat). "
            f"Son tamamlanan tarama: {done.strftime('%Y-%m-%d %H:%M UTC')}. {where}")


def _open_issue(api: veri_tetik.Api, own: str) -> dict | None:
    issues = api("GET", f"repos/{own}/issues?state=open&per_page=100")
    return next((issue for issue in issues if issue.get("title") == ISSUE_TITLE and "pull_request" not in issue
                 and (issue.get("user") or {}).get("login") == ISSUE_AUTHOR), None)


def check(data: veri_tetik.Api, own_api: veri_tetik.Api, send: Send | None, *, now: datetime | None = None,
          repo: str = veri_tetik.REPO, own: str = "yagiz-demir1/vela") -> dict:
    """Bir gözcü turu. `data`: tarama deposunun API'si (okuma), `own_api`: bu deponun API'si (kayıt), `send`: bildirim
    (None: kanal yok). Döner: {state: tamam | uyarildi | kesinti (daha önce bildirildi) | duzeldi | okunamadi, text}."""
    now = now or datetime.now(timezone.utc)
    done, denied = None, 0
    try:
        try:
            done = last_completed(data, repo)
        except urllib.error.HTTPError as error:
            if error.code not in DENIED:
                raise
            denied = error.code  # anahtar bitmiş: geçici hata değil, kesintidir
        issue = _open_issue(own_api, own)
    except (OSError, ValueError) as error:  # API geçici olarak okunamadı: karar verilmez, sonraki tur bakar
        return {"state": "okunamadi", "text": type(error).__name__}
    late = done is None or now - done >= timedelta(hours=LIMIT_HOURS)
    if late and issue is not None:
        return {"state": "kesinti", "text": message(done, now, denied)}
    if late:
        text = message(done, now, denied)
        if send is not None:
            send(text)
        own_api("POST", f"repos/{own}/issues", {"title": ISSUE_TITLE, "body": text})
        return {"state": "uyarildi", "text": text}
    if issue is None:
        return {"state": "tamam", "text": f"son tamamlanan tarama {done.strftime('%Y-%m-%d %H:%M UTC')}"}
    text = f"Haber taraması yeniden tamamlandı ({done.strftime('%Y-%m-%d %H:%M UTC')})."
    if send is not None:  # uyarıdaki sıra: önce bildirim; gönderilemezse kayıt açık kalır ve sonraki tur yeniden dener
        send(text)
    own_api("POST", f"repos/{own}/issues/{issue['number']}/comments", {"body": text})
    own_api("PATCH", f"repos/{own}/issues/{issue['number']}", {"state": "closed"})
    return {"state": "duzeldi", "text": text}


def posta(server: str, address: str, password: str, to: str = "") -> Send:
    """E-posta göndericisi. `server`: "sunucu" ya da "sunucu:kapı"; `address`: giriş adı ve gönderen; `to`: alıcı
    (boşsa gönderen adresin kendisi). Şifresiz gönderim yoktur; reddedilen giriş ya da alıcı hatadır (OSError)."""
    host, _, port = server.partition(":")
    number = int(port) if port else SSL_PORT

    def send(text: str) -> None:
        mail = EmailMessage()
        mail["Subject"] = SUBJECT + text.split(". ")[0].rstrip(".")
        mail["From"], mail["To"] = address, to or address
        mail["Date"], mail["Message-ID"] = formatdate(), make_msgid(domain=address.rpartition("@")[2] or None)
        mail.set_content(text, cte="quoted-printable")  # 8 bitlik gövde sunucuya bildirilmeden gönderilmez
        context = ssl.create_default_context()
        encrypted = number == SSL_PORT
        link = (smtplib.SMTP_SSL(host, number, timeout=30, context=context) if encrypted
                else smtplib.SMTP(host, number, timeout=30))
        with link:
            if not encrypted:
                link.starttls(context=context)
            link.login(address, password)
            link.send_message(mail)

    return send


def main(argv: list[str] | None = None) -> int:
    data, own = os.environ.get(ENV_DATA, "").strip(), os.environ.get(ENV_OWN, "").strip()
    server, address, password, to = (os.environ.get(name, "").strip() for name in ENV_MAIL)
    try:
        send = posta(server, address, password, to) if server and address and password else None
        if os.environ.get(ENV_TRY) == "1":  # kurulum denemesi (iş akışında "Bildirim kanalını dene"): sadece kanal gerekir
            if send is None:
                print("::error::deneme bildirimi gönderilemedi: posta gizli değişkenleri eksik.")
                return 1
            send("Tarama gözcüsü deneme bildirimi: kanal çalışıyor.")
            print("tarama gözcüsü: deneme bildirimi gönderildi")
            return 0
        if not data or not own:
            print(f"::warning::{ENV_DATA} ya da {ENV_OWN} yok; tarama gözcüsü çalışmadı.")
            return 0
        if send is None:
            print("::notice::posta gizli değişkenleri eksik; kesintide sadece kayıt (issue) açılır.")
        result = check(veri_tetik.github_api(data), veri_tetik.github_api(own), send,
                       own=os.environ.get("GITHUB_REPOSITORY", "yagiz-demir1/vela"))
    except Exception as error:  # noqa: BLE001 — ayrıntı yazılmaz: hata metni posta adresini ya da ayarı taşıyabilir
        print(f"::error::tarama gözcüsü bildirimi tamamlayamadı ({type(error).__name__}); sonraki tur yeniden dener.")
        return 1
    print(f"tarama gözcüsü: {result['state']} ({result['text']})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
