#!/usr/bin/env bash
# Yerelde hızlı test (13.12, G-701): verdiğin test dosyaları + koruma testleri.
#
#   bash araclar/hizli_test.sh tests/test_factor.py tests/tarayici/test_faktor_testi.py
#
# Yollar depo köküne göre verilir (betik önce depo köküne geçer).
#
# Bütün testler burada ÇALIŞMAZ: onlar öneride (PR) GitHub'da çalışır (5 makinede ~2 dk; bulut oturumunda ~5 dk
# sürüyordu). Koruma testleri, ilgisiz görünen bir değişiklikle de düşebilen depo geneli kontrollerdir: ölü kod,
# kopya kod, ölü CSS, çeviri anahtarları, test yalıtımı, iş akışları, sayfa dosyaları, dosya adları, geleceğe bakma.
# Yeni bir depo geneli kontrol eklersen buraya da yaz (tests/test_test_isolation.py listeyi denetler).
set -euo pipefail
cd "$(dirname "$0")/.."

KORUMA=(
  tests/test_olu_kod.py
  tests/test_tekrar_kod.py
  tests/test_olu_css.py
  tests/test_ceviri.py
  tests/test_ceviri_kaynak.py
  tests/test_test_isolation.py
  tests/test_is_akislari.py
  tests/test_web_frontend.py
  tests/test_depo_duzeni.py
  tests/test_no_lookahead.py
)

exec python -m pytest -n auto --dist worksteal "${KORUMA[@]}" "$@"
