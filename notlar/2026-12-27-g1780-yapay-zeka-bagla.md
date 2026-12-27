# G-1780 · Ayarlar'da "Yapay zekânı bağla" düğmesi

Ayarlar → Entegrasyon'da Gemini anahtarı yerine tek düğme var. Velmast bilgisayardaki Claude Code, Gemini CLI, Codex ve
Cursor'u bulur; "Bağla" MCP kaydını programın kendi ayar dosyasına yazar, "Bağlantıyı kes" siler. Komut kopyalamak yalnız
"Başka bir program" için ya da dosya güvenle değiştirilemediğinde gerekir.

## Karar: kaydı Velmast yazar, yalnız kendi satırına dokunur
Programların "mcp add" komutunu çalıştırmak yerine dosya yazılır: komut kurulu olmasa da (eklenti, masaüstü uygulaması) çalışır.
Dosya okunamıyorsa, yorum içeriyorsa ya da sonuç `velmast` dışında farklı çıkıyorsa yazılmaz; metin elle eklenir. Yeniden bağlarken kullanıcının kayda eklediği alanlar kalır.
Eski sürümden kalan anahtar son programla birlikte silinmez: tanınmayan bir program da kullanıyor olabilir.
Son program çıkınca anahtar silinir; metni elle ekleyen varsa (`elle`) bağlantı açık kalır.

## Karar: Gemini anahtarı küçük satırda kalır
"Yapay zekayla" strateji üretme ve Tarayıcı'daki "Formüle çevir" onu ister; sitede bağlantı olmadığı için tek yol odur.

## Kalan
- Claude'un masaüstü sohbeti yerel HTTP adresine bağlanamaz; araya bir köprü (stdio) gerekir.
- Velmast başka kapıdan (8001–8010) açılırsa kayıt eskir; ekran "Yeniden bağla" gösterir.
- Cursor'un kendisiyle denenmedi (yalnız dosya biçimi); Codex'te kayıt okundu, bağlantı denenmedi.
