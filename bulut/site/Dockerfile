# Velmast'ın site kipi (G-1300): bir kişinin kutusu. Kurulum ve çalıştırma: bulut/site/KURULUM.md
#
#   docker build -f bulut/site/Dockerfile --build-arg SURUM="$(git log -1 --format='%H %cs')" -t adiutorius .
#
# Program /app'tedir ve değişmez; yazdığı her şey çalışma klasörüne, yani kişinin klasörüne (/kisi) gider.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
# Tek tek: .dockerignore'u okumayan eski Docker kurucusu da geliştirenin kendi kayıtlarını kutuya koyamasın.
COPY veri/semboller.csv veri/endeks_degisiklikleri.csv veri/bilanco_gunleri.csv ./veri/
COPY veri/faiz ./veri/faiz
COPY veri/makro ./veri/makro
COPY veri/jeopolitik ./veri/jeopolitik
COPY veri/bildirimler ./veri/bildirimler
COPY veri/haber/on_filtre.csv ./veri/haber/
RUN python -m compileall -q src

# Kök yetkisi yok; numara sabit: sunucuda kişi klasörlerinin sahibi de bu olmalı.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin kisi && install -d -o kisi -g kisi /kisi
USER 10001:10001
WORKDIR /kisi

ARG SURUM=""
ENV VELA_SURUM="${SURUM}" \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/kisi \
    VELA_DEPO_DIR=/kisi/depo \
    VELA_CACHE_DIR=/kisi/fiyatlar \
    VELA_YEDEK_DIR=/kisi/yedekler

EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/robots.txt', timeout=8)"]

# VELA_WEB_ADRESI verilmezse program dış adı dinlemeyi reddeder ve kutu açılmaz.
CMD ["python", "-m", "vela.web", "--adres", "0.0.0.0", "--port", "8000"]
