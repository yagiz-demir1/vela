#!/bin/bash
# Kiralık sunucuyu siteye hazırlar (G-1353). Temiz Ubuntu 24.04 ya da yenisi; kök yetkisiyle çalışır:
#
#   sudo git clone <deponun adresi> /opt/adiutorius/depo
#   sudo bash /opt/adiutorius/depo/bulut/site/kur.sh                # hepsini kurar; yeniden çalıştırmak zararsızdır
#   sudo bash /opt/adiutorius/depo/bulut/site/kur.sh anahtar tunel  # Cloudflare tünelinin anahtarını sorar
#   sudo bash /opt/adiutorius/depo/bulut/site/kur.sh anahtar veri   # veri deposunun salt okunur anahtarını sorar
#   sudo bash /opt/adiutorius/depo/bulut/site/kur.sh kontrol        # her parça çalışıyor mu
#
# Gizli anahtar bu dosyada ve depoda yoktur: sorulur, ekranda görünmez, yalnız kökün açabildiği klasöre yazılır.
set -euo pipefail
umask 022

DEPO=/opt/adiutorius/depo
KURULU=/opt/adiutorius/site
KOK=/srv/adiutorius
GIZLI=$KOK/gizli
AYAR=/etc/adiutorius.env
BURASI=$DEPO/bulut/site
ZAMANLAYICILAR=(kutu-ac.timer veri-paketi.timer gece-bakimi.timer)

yaz() { printf '\n== %s\n' "$*"; }
uyar() { printf 'DİKKAT: %s\n' "$*" >&2; }
dur() { printf 'DURDU: %s\n' "$*" >&2; exit 1; }

ortam() {
  [[ $EUID -eq 0 ]] || dur "sudo ile çalıştır"
  [[ $(readlink -f "${BASH_SOURCE[0]}") == "$BURASI/kur.sh" ]] || dur "depo $DEPO klasöründe olmalı"
  # shellcheck disable=SC1091
  . /etc/os-release
  [[ $ID == ubuntu && ${VERSION_ID%%.*} -ge 24 ]] || dur "Ubuntu 24.04 ya da yenisi gerekli, bu: $PRETTY_NAME"
  install -d -m 755 /run/sshd  # SSH istek gelince başlıyorsa klasör henüz yoktur ve `sshd -T` cevap vermez
}

paketler() {
  yaz "Paketler ve güvenlik güncellemeleri"
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  apt-get update -q
  local docker=()
  docker compose version >/dev/null 2>&1 || docker=(docker.io docker-compose-v2 docker-buildx)
  apt-get install -y -q --no-install-recommends "${docker[@]}" ca-certificates e2fsprogs git openssl ufw unattended-upgrades
  # Çekirdek güncellemesi yeniden başlatma ister; gece bakımından (02:30-04:30 UTC) sonra yapılır.
  cat > /etc/apt/apt.conf.d/52adiutorius <<'AYARLAR'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "05:00";
AYARLAR
}

takas() {
  yaz "Takas alanı"
  if [[ -n $(swapon --noheadings) ]]; then echo "zaten var"; return; fi
  if [[ ! -e /takas ]]; then
    fallocate -l 4G /takas.yeni
    chmod 600 /takas.yeni
    mkswap /takas.yeni >/dev/null
    mv /takas.yeni /takas
  fi
  grep -q '^/takas ' /etc/fstab || echo '/takas none swap sw 0 0' >> /etc/fstab
  swapon /takas || uyar "takas alanı açılamadı; kurulum sürüyor"
}

docker_ayari() {
  yaz "Docker ayarı"
  # Kişi başına bir ağ açılır: küçük ağlar, kapının 172.30.0.0/24 ağıyla çakışmayan aralıktan.
  local yeni=/etc/docker/daemon.json.yeni
  install -d /etc/docker
  cat > $yeni <<'AYARLAR'
{
  "default-address-pools": [{"base": "172.20.0.0/14", "size": 24}],
  "live-restore": true,
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "3"}
}
AYARLAR
  if [[ ! -e /etc/docker/daemon.json ]]; then
    mv $yeni /etc/docker/daemon.json
    if systemctl is-active --quiet docker; then systemctl restart docker; fi
  elif cmp -s $yeni /etc/docker/daemon.json; then
    rm $yeni
  else
    rm $yeni
    uyar "/etc/docker/daemon.json başka biri tarafından yazılmış, dokunulmadı"
  fi
}

duvar() {
  yaz "Güvenlik duvarı"
  # Kutuda kişinin yazdığı kod çalışır: sağlayıcının iç bilgi adresine (169.254.169.254) ulaşamasın;
  # ad çözümü (53) açık kalır, bazı sağlayıcılarda o da aynı adrestedir.
  # Kural dosyasında Türkçe harf olmaz: ufw onu ASCII olarak yeniden yazar ve düşer.
  if ! grep -q 'ADIUTORIUS' /etc/ufw/after.rules; then
    cat >> /etc/ufw/after.rules <<'KURALLAR'

# ADIUTORIUS: kutular ve oteki Docker aglari
*filter
:DOCKER-USER - [0:0]
-F DOCKER-USER
-A DOCKER-USER -d 169.254.0.0/16 -p udp --dport 53 -j RETURN
-A DOCKER-USER -d 169.254.0.0/16 -p tcp --dport 53 -j RETURN
-A DOCKER-USER -d 169.254.0.0/16 -j DROP
-A DOCKER-USER -j RETURN
COMMIT
KURALLAR
  fi
  ufw default deny incoming >/dev/null
  ufw default allow outgoing >/dev/null
  local port portlar
  portlar=$(sshd -T 2>/dev/null | awk '$1 == "port" {print $2}' || true)
  for port in ${portlar:-22}; do ufw allow "$port/tcp" >/dev/null; done
  # Kutular sunucunun kendisine (SSH) bağlanamaz. Yalnız Docker'ın aralıkları: sağlayıcının iç ağı da 172.16.0.0/12'de olabilir.
  local ag
  for ag in 172.17.0.0/16 172.20.0.0/14 172.30.0.0/24; do ufw prepend deny from $ag >/dev/null; done
  ufw --force enable >/dev/null
  ufw reload >/dev/null
  ufw status
}

ssh_girisi() {
  yaz "SSH: yalnız anahtarla giriş"
  local kisi=${SUDO_USER:-root} ev
  ev=$(getent passwd "$kisi" | cut -d: -f6)
  if ! grep -qsE '^(ssh-|ecdsa-|sk-)' "$ev/.ssh/authorized_keys"; then
    uyar "$kisi için SSH anahtarı yok: şifreyle giriş AÇIK kaldı (kapatılsaydı sunucuya girilemezdi)."
    uyar "Anahtar ekle (KURULUM.md), sonra kur.sh'yi yeniden çalıştır."
    return
  fi
  local dosya=/etc/ssh/sshd_config.d/00-adiutorius.conf  # ilk okunan değer geçerlidir
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > $dosya
  if ! sshd -t; then rm $dosya; dur "SSH ayarı geçersiz, geri alındı"; fi
  systemctl reload-or-restart ssh
  echo "Bu pencereyi kapatmadan ikinci bir pencereden girişi dene."
}

dosyalar() {
  yaz "Klasörler ve görevler"
  install -d $KOK $KOK/yer-yok $KOK/kisiler $KURULU
  install -d -m 700 $GIZLI $KOK/diskler $KOK/yedekler
  install -d -o 10001 -g 10001 -m 700 $KOK/paket
  install -d -o 10002 -g 10002 -m 700 $KOK/kapi
  if [[ ! -s $GIZLI/kapi_anahtari ]]; then
    openssl rand -hex 32 | install -o 10002 -g 10002 -m 400 /dev/stdin $GIZLI/kapi_anahtari
  fi
  [[ -e $AYAR ]] || printf '# Sitenin adresi. Belirli bir sürümde kalmak için: SURUM=v...\nADRES=https://app.velmast.com\n' > $AYAR
  install -m 644 $BURASI/*.py $BURASI/*-compose.ornek.yml $KURULU/
  install -m 644 $BURASI/*.service $BURASI/*.timer /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now docker
  systemctl enable --now kisi-diskleri.service || uyar "bir kişinin diski bağlanamadı: journalctl -u kisi-diskleri"
}

ayarlari_al() {
  set -a
  # shellcheck disable=SC1090
  . $AYAR
  set +a
}

program() {
  yaz "Programın imajı (ilk seferde 3-10 dakika)"
  if ! python3 -I $KURULU/gece.py guncelle --depo $DEPO; then
    docker image inspect adiutorius >/dev/null 2>&1 || dur "imaj hazırlanamadı, nedeni yukarıda"
    uyar "yeni sürüm hazırlanamadı, kurulu olan kullanılıyor"
  fi
  docker network inspect kapi >/dev/null 2>&1 || docker network create --subnet 172.30.0.0/24 kapi >/dev/null
  docker compose -p kapi -f $KURULU/kapi-compose.ornek.yml up --detach --no-build --pull never --wait --wait-timeout 120
  systemctl enable --now "${ZAMANLAYICILAR[@]}"
}

tunel() {
  [[ -s $GIZLI/tunel_anahtari ]] || { uyar "tünel anahtarı yok: sudo bash $BURASI/kur.sh anahtar tunel"; return; }
  docker compose -p tunel -f $KURULU/tunel-compose.ornek.yml up --detach --quiet-pull --wait --wait-timeout 90 "$@" \
    || uyar "tünel Cloudflare'e bağlanamadı (anahtar yanlış olabilir): docker logs tunel"
}

anahtar() {
  local ad=${1:-} sahip deger
  case $ad in
    tunel) sahip=65532 ;;
    veri) sahip=10001 ;;
    *) dur "kullanım: kur.sh anahtar tunel|veri" ;;
  esac
  [[ -d $GIZLI ]] || dur "önce kur.sh çalışmalı"
  read -r -s -p "$ad anahtarını yapıştır (ekranda görünmez), Enter: " deger || true
  echo
  deger=${deger##* }  # panelin verdiği komutun tamamı yapıştırılırsa anahtar son kelimedir
  [[ $deger =~ ^[A-Za-z0-9_=+/.-]{20,}$ ]] || dur "bu bir anahtara benzemiyor, hiçbir şey değişmedi"
  printf '%s' "$deger" | install -o $sahip -g $sahip -m 400 /dev/stdin "$GIZLI/${ad}_anahtari"
  if [[ $ad == tunel ]]; then
    tunel --force-recreate
  else
    echo "Paket iniyor (~90 MB)"
    systemctl start veri-paketi.service || dur "inmedi: journalctl -u veri-paketi -n 20"
  fi
}

# shellcheck disable=SC2329  # denetimler `bak` ile adlarından çağrılır
kontrol() {
  local eksik=0 ad
  bak() { if "${@:2}" >/dev/null 2>&1; then echo "  tamam  $1"; else echo "  EKSİK  $1"; eksik=1; fi; }
  saglikli() { [[ $(docker inspect --format '{{.State.Health.Status}}' "$1") == healthy ]]; }
  sifre_kapali() { [[ $(sshd -T) == *"passwordauthentication no"* ]]; }
  duvar_acik() { [[ $(ufw status) == "Status: active"* ]]; }
  taze_paket() { [[ -n $(find "$KOK/paket/icerik.json" -mmin -5760) ]]; }
  sorunsuz() { ! systemctl is-failed --quiet "$1"; }
  yaz "Kontrol"
  bak "güvenlik duvarı açık" duvar_acik
  bak "SSH'ye şifreyle girilmiyor" sifre_kapali
  bak "takas alanı var" grep -q '^/' /proc/swaps
  bak "programın imajı var" docker image inspect adiutorius
  bak "kapı çalışıyor" saglikli kapi
  bak "tünel Cloudflare'e bağlı" saglikli tunel
  bak "veri paketi son 4 günde yenilendi" taze_paket
  for ad in "${ZAMANLAYICILAR[@]}"; do bak "$ad çalışıyor" systemctl is-active --quiet "$ad"; done
  for ad in kisi-diskleri kutu-ac veri-paketi gece-bakimi; do bak "$ad son çalışmasında hata vermedi" sorunsuz $ad.service; done
  echo "  kutular: $(docker ps --format '{{.Names}}' | grep -c '^kutu-' || true) / 8, boş disk: $(df -h --output=avail $KOK | tail -1 | tr -d ' ')"
  echo "  son yedek: $(find $KOK/yedekler -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort | tail -1)"
  [[ -e /var/run/reboot-required ]] && echo "  gece 05:00 UTC'de yeniden başlayacak"
  return $eksik
}

ana() {
  ortam
  case ${1:-kur} in
    kur)
      docker_ayari; paketler; takas; dosyalar; duvar; ssh_girisi
      ayarlari_al
      program
      tunel
      kontrol || echo "EKSİK yazanlar tamamlanınca: sudo bash $BURASI/kur.sh kontrol"
      ;;
    anahtar) ayarlari_al; anahtar "${2:-}" ;;
    kontrol) kontrol ;;
    *) dur "bilinmeyen iş: $1 (kur, anahtar, kontrol)" ;;
  esac
}

# Dosyanın tamamı okunduktan sonra başlar: güncelleme çalışırken betiğin kendisini değiştirebilir.
ana "$@"; exit
