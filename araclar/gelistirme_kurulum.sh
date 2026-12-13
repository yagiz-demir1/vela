#!/usr/bin/env bash
# Ortamı kurar: Python paketlerini yükler.
# Sadece geliştirme ortamı (Mac/Linux, GitHub); kullanıcılar Adiutorius.exe'yi kurar.
# Kullanım (depo kökünden): bash araclar/gelistirme_kurulum.sh
set -euo pipefail

python -m pip install --upgrade pip --disable-pip-version-check -q
# Tek pip çağrısı (paketler bir kez çözülür): uygulama paketleri, test araçları (tarayıcı testleri, G-079)
# ve projenin kendisi (src/vela) düzenlenebilir modda; böylece
# 'python -m vela.run' ve 'python -m vela.web' her klasörden çalışır.
python -m pip install --disable-pip-version-check -r requirements.txt -r requirements-test.txt -e .

echo "Kurulum tamam. Testler için: python -m pytest"
