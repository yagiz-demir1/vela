# Kararlar

Kararlar tek dosyada tutulmaz; böylece aynı anda açık öneriler çakışmaz. Bu dosyaya karar ekleme.

- **Yeni kararlar** (25.12.2026'dan sonra): `notlar/` altında, işin kendi notunda "Karar" başlığıyla. Biçim: `notlar/README.md`.
- **Eski kararlar:** `arsiv/KARARLAR.md`. Koddaki ve belgelerdeki "KARARLAR <tarih>" atıfları oradadır.

Ara (`<konu>`: görev numarası, modül adı ya da konu):

```bash
grep -rniE '^#.*<konu>' notlar arsiv/KARARLAR.md   # başlıklarda
grep -rn 'G-1300' notlar arsiv/KARARLAR.md | cut -c1-200   # metinde
```
