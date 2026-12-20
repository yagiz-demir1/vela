# Gemini ile yan iş: kurulum (Yağız'ın bilgisayarında)

Kurallar `GEMINI.md`'dedir. Kota notu: **Google AI Plus** aboneliği Gemini CLI için "desteklenmeyen kademe"ydi (resmî kota sayfası); Antigravity'nin kotası hesabın planına göre değişir, Plus'a özel ek kota varsayma. Jules'ta sınırlar: Ücretsiz 15, AI Pro 100, AI Ultra 300 görev/gün;
Plus listede yok. Kaynaklar: Gemini CLI `docs/resources/quota-and-pricing.md`, https://jules.google/docs/usage-limits/

## A. VS Code + Antigravity eklentisi (kullanılan yol)
Gemini CLI kişisel hesaplarda kapandı; Yağız'ın kullandığı yol VS Code'daki Antigravity eklentisidir.
1. VS Code'u aç, Antigravity eklentisini kur ve Google hesabıyla giriş yap.
2. Depo klasörünü aç (`File → Open Folder` → depo klasörü). `GEMINI.md` ve `AGENTS.md` kökte durur.
3. PR için GitHub CLI giriş yapılmış olmalı: terminalde `gh auth login` (bir kez).
4. Antigravity sohbetine şu cümleyi yapıştır (`G-xxx` yerine `BACKLOG.md`'deki `[gemini]` görev numarasını, `<konu>` yerine kısa bir dal adını yaz):

```
GEMINI.md'ye uy, BACKLOG'daki [gemini] G-xxx görevini yap, gemini/<konu> dalında PR aç, main'e yazma.
```

5. PR'ı Claude inceler; birleştirmeyi yalnız Yağız onaylar. Gemini kendi PR'ını birleştirmez.
Not: Eski Gemini CLI (`npm install -g @google/gemini-cli`) kişisel hesapta artık çalışmaz; kullanma.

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
