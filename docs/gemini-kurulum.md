# Gemini ile yan iş: kurulum (Yağız'ın bilgisayarında)

Kurallar `GEMINI.md`'dedir. Önemli: **Google AI Plus** aboneliği Gemini CLI için "desteklenmeyen kademe"dir
(resmî kota sayfası). "Google ile giriş" yine çalışır ama ücretsiz kademenin kotasını kullanır (günde ~1.000 istek,
Code Assist Individual); Plus'a özel ek kota vermez. Jules'ta sınırlar: Ücretsiz 15, AI Pro 100, AI Ultra 300 görev/gün;
Plus listede yok. Kaynaklar: Gemini CLI `docs/resources/quota-and-pricing.md`, https://jules.google/docs/usage-limits/

## A. Gemini CLI (önerilen)
1. Node.js 20+ kur (nodejs.org).
2. `npm install -g @google/gemini-cli`
3. Depo klasöründe `gemini` yaz; "Sign in with Google" seç, tarayıcıda hesabı seç.
4. `GEMINI.md` ve `.gemini/settings.json` depoda hazır; ek ayar gerekmez. Kontrol: `gemini` içinde `/memory show`.
5. İş ver: "BACKLOG.md'deki `[gemini]` görevini al, `GEMINI.md` kurallarıyla yap, dal + PR aç."
   PR için `gh auth login` (GitHub CLI) gerekir.

## B. Jules (jules.google, tarayıcıda)
1. jules.google → Google ile giriş → GitHub'ı bağla → `yagiz-demir1/vela` seç.
2. Jules `AGENTS.md`'yi okur, `GEMINI.md`'yi okumaz: her görev metnine "önce GEMINI.md'yi oku ve uy" yaz.
3. PR'ı Jules açar; başlığı `[gemini]` ile başlat ve birleştirme Yağız'ın onayına kalır.

## C. Sohbetten kopyala-yapıştır (kurulumsuz)
gemini.google.com'a ilgili dosyayı ve `GEMINI.md`'yi yapıştır, değişikliği iste, çıktıyı elle dosyaya koy.
Kota sohbetin kotasıdır; ama test çalıştırmaz, dal/PR açmaz: yalnız küçük metin/çeviri işleri için.

## Ücretsiz yardımcılar (kod yazmadan yardım)
- **CodeRabbit:** GitHub'a bağlı; açılan PR'ları otomatik inceler ve yorum yazar. Yorum gelmezse PR'a `@coderabbitai review` yaz.
- **GitHub Copilot (ücretsiz plan):** VS Code'a yerleşik; kod tamamlama ve sohbet için kullanılır.
- **Antigravity (VS Code eklentisi):** Gemini'yi VS Code içinde çalıştırır. Gemini CLI'nin yerine geçmesi beklenen araç.
- **Gemini CLI kişisel hesap:** Arama sonuçlarına göre Gemini CLI 18.06.2026 itibarıyla Antigravity CLI'ye geçiyor; bu bölümü kullanmadan önce güncel durumu kontrol et.
