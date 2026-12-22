"""Araştırma ajanı (Faz 3, G-097): dil modelinin yazdığı aday stratejileri değerlendirir ve kaydeder.

- `evaluate`: bir adayın varlık evrenindeki sonucu (eşit ağırlıklı portföy, al-tut, kayan pencere, maliyet).
- `store`: araştırma oturumları ve adaylar (sonuç veritabanında).
- `chance`: bütün adayların birlikte şans testi (Romano-Wolf, G-885).
- `session`: araştırma döngüsü, özet (şans testi ve karar) ve bir kez yapılan final testi.

Ajan araştırır; karar test edilmiş motorda kalır (HEDEF ilke 1). Adaylar sadece geliştirme döneminde denenir.
"""
