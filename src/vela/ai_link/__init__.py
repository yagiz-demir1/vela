"""Yapay zekâ bağlantısı (G-1550): Claude gibi bir yardımcı programı ekrana tıklamadan kullanır (MCP).

- `access`: bağlantı açık mı, anahtarı ne. Varsayılan kapalı.
- `programs`: kaydı Claude Code, Gemini CLI, Codex ve Cursor'un ayar dosyasına yazma/silme (G-1780).
- `server`: `/mcp` adresi (Model Context Protocol, HTTP) ve Ayarlar'ın açma/kapama yolu.
- `calls`: programın kendi API'sine süreç içinden istek ve uzun süren işler.
- `tools`: araçların listesi. `guide`: strateji kodunun rehberi. `shape`: cevapların kısaltılması ve final süzgeci.

Araçlar hesap yapmaz: hepsi sayfanın kullandığı yolları çağırır. Böylece deneme sayımı, sonuç geçmişi, kod denetimi ve
final dönemi sınırı ekrandaki testle aynıdır ve bağlantıdan aşılamaz.
"""
