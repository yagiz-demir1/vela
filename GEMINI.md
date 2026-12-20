# Gemini için kurallar (yan işler)

@AGENTS.md

Bu dosya `AGENTS.md`'yi tamamlar; çelişkide **daha kısıtlayıcı olan** geçerlidir. Yağız yan işleri Gemini'ye
yaptırır (Claude kotası bittiğinde ya da ucuz işler için). Aşağıdaki sınırlar pazarlık konusu değildir.

## İzinli alanlar

- Arayüz ve tasarım: `src/vela/web/static/css/`, `src/vela/web/static/js/` içindeki görünüm düzeni, `index.html`.
- Çeviri: `src/vela/web/static/i18n/en.json` ve `de.json` (anahtarlar `tr` ile aynı kalır, eksik anahtar bırakma).
- Metinler: `README.md`, `docs/`, rehber ve yardım metinleri.
- Küçük, bağımsız ekranlar: mevcut kodu bozmayan, tek dosyada biten yeni sekme ya da kart.

## YASAK (hiçbir koşulda)

- `src/vela/causal/`, `src/vela/data/`, `src/vela/research/`, `src/vela/engine/`, `src/vela/validation/`.
- `yagiz-demir1/vela-veri` deposu ve veri/haber/nedensellik işleri; `veri/` altındaki dosyalar.
- Testleri silmek, atlatmak, zayıflatmak; `HEDEF.md`, `AGENTS.md`, `DERSLER.md`, `GEMINI.md`, `.github/` değiştirmek.
- `main`'e doğrudan yazmak, kendi PR'ını birleştirmek, API anahtarı/şifre/token yazmak, gerçek para ya da aracı kurum emri.

İş izinli alanın dışına taşıyorsa **dur**, PR açıklamasına nedenini yaz, kalanını yapma.

## Çalışma düzeni

1. Her iş `BACKLOG.md`'de `GOREV_SABLONU.md` biçiminde yazılmış olmalı ("Dokunulacak dosyalar" ve "Kapsam dışı" dahil).
   Şablonsuz iş alma. Başlığı `[gemini]` ile başlayan görev yoksa Yağız'a sor.
2. Her iş ayrı dal (`gemini/<konu>`) ve tek PR. PR başlığı `[gemini] <görev adı>`.
3. Önce test (bitme şartı), sonra kod. Yerelde: `bash araclar/hizli_test.sh <ilgili test dosyaları>`; bütün testler GitHub'da çalışır, yeşil olmadan birleştirme isteme.
4. Açık PR sayısı (Claude'unkiler dahil) 3 veya fazlaysa yeni iş alma. Açık bir Claude PR'ının dokunduğu dosyaya dokunma
   (`gh pr list` ve `gh pr diff --name-only` ile bak); `app.js`, `app.css`, `sunucu.py` gibi sık değişenlerde özellikle dikkat et.
5. PR'ı Claude inceler, birleştirmeyi yalnız Yağız onaylar. Sen birleştirme.
6. Ekran değişikliğinde ekran görüntüsünü PR'a ekle; yeni kullanıcı metni `tr`, `en`, `de` üçünde birlikte gelir.
