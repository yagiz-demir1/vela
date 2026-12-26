# G-1695 · Programdaki kalan uzun metinler kısaldı

G-1665'ten sonra kalan, JavaScript ve sunucudan gelen 39 metin (rehber adımları, sonuç notları, ipuçları) TR, EN ve
DE'de kısaltıldı; her biri en çok 160 karakter. Karşılığı kalmayan 3 sözlük anahtarı silindi.

## Karar: sınır testle korunuyor
`tests/test_aciklamalar.py`, kaynakta yazan ve sözlükte 160 karakterden uzun anahtarı kalan metinde düşer.
Nedensellik (`causal*`) dışarıda: o iş duraklatıldı.

## Kalan
Nedensellik sayfasının ve kartlarının uzun metinleri. İçinde sayı geçen (kalıplı) metinler denetlenmiyor.
