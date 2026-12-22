#!/usr/bin/env bash
# Adiutorius'u Mac'te ve Linux'ta kaynak koddan açar (G-921); Windows'ta Adiutorius.exe kullanılır.
#
#   git clone https://github.com/yagiz-demir1/vela.git
#   bash vela/araclar/mac_linux.sh
#
# İlk açılışta depo klasöründe .venv ortamını kurar (birkaç dakika, internet ister). Sonraki açılışlarda ana daldaysa
# yeni kodu alır, paket listesi değiştiyse yeniden kurar ve programı tarayıcıda açar. Kapatmak için Ctrl+C.
# Veriler: ~/.local/share/Adiutorius. Verilen seçenekler programa geçer (ör. --test, --tarayici-acma).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

python=""
for aday in "${ADIUTORIUS_PYTHON:-}" python3.13 python3.12 python3; do
  if [ -n "$aday" ] && command -v "$aday" >/dev/null 2>&1 \
    && "$aday" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    python="$aday"
    break
  fi
done
if [ -z "$python" ]; then
  echo "Python 3.12 ya da yenisi gerekiyor: https://www.python.org/downloads/ (Mac: brew install python@3.13)" >&2
  exit 1
fi

# Sadece ana dalda ve elle değiştirilmemiş kopyada; internet yoksa eldeki sürümle açılır.
if [ "$(git branch --show-current 2>/dev/null || true)" = "main" ] && [ -z "$(git status --porcelain -uno)" ]; then
  git pull --ff-only --quiet || echo "Yeni sürüm alınamadı; eldeki sürümle açılıyor."
fi

ozet="$(cat requirements.txt pyproject.toml | cksum)"
if [ ! -x .venv/bin/python ] || [ "$(cat .venv/adiutorius-paketler 2>/dev/null || true)" != "$ozet" ]; then
  echo "Paketler kuruluyor (birkaç dakika sürebilir)…"
  [ -x .venv/bin/python ] || "$python" -m venv .venv || {
    echo "Sanal ortam kurulamadı. Ubuntu/Debian: sudo apt install python3-venv" >&2
    exit 1
  }
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt -e .
  echo "$ozet" > .venv/adiutorius-paketler
fi

exec .venv/bin/python -m vela.web.masaustu "$@"
