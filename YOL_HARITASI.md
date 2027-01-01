# Mimari ilkeler

Bu dosya `HEDEF.md`'deki hedefin kodda hangi ilkelerle kurulduğunu anlatır. Hedefin kendisi `HEDEF.md`'dedir;
çelişki olursa `HEDEF.md` geçerlidir. Kararların gerekçesi `notlar/` ve `arsiv/KARARLAR.md`'de, görev sırası `BACKLOG.md`'dedir.
Uzun vadeli maddeler, öncelikleri ve tamamlanma ölçütleri: `docs/yol-haritasi.md`.
(13.12: eski faz sırası, 28.11 incelemesi ve Gemini/Cursor bölümü silindi; hepsi tamamlandı ya da geçersiz. Eski hâli
git geçmişinde.)

1. **Her şey aynı arayüzü konuşur.** Pozisyon üreten her şey (klasik strateji, kural kurucu, kombinasyon, ileride nedensel sinyal ve öğrenen model) şu biçimdedir: fiyat tablosu (+ ek veri) ve parametreler → her gün −1 ile 1 arası pozisyon. Böylece hepsi birbiriyle birleştirilebilir.
2. **Eklentiler kayıt sistemiyle eklenir** (G-047). Yeni strateji, gösterge, veri kaynağı ya da model eklemek için çekirdek dosyalarına dokunulmaz; `plugins/` klasörüne bir modül eklenir ve kendini kaydeder. Her eklentinin bir kartı vardır (kaynak, hipotez, parametreler).
3. **Deneyler veridir.** Bir deney bir JSON tanımıdır (G-049): varlık, strateji ağacı, tarih, maliyet, dönem. Aynı tanım her zaman aynı özeti (hash) ve aynı sonucu verir. Araştırma ajanı kod yazmaz, tanım yazar; motor çalıştırır. Bu, `HEDEF.md`'deki "ajan araştırır, test edilmiş motor karar verir" ilkesinin kodu. (05.12 güncellemesi: Yağız'ın kararıyla araştırma ajanı adayları Python koduyla yazar; kod ayrı süreçte çalışır, değerlendirmeyi yine test edilmiş motor yapar. Bkz. `arsiv/KARARLAR.md`.)
4. **Ayarlanan her şey eğit/test ayrımından geçer** (G-050). Parametre seçen, ağırlık öğrenen ya da ilişki tahmin eden her bileşen `fit(eğitim)` → `positions(test)` arayüzünü kullanır ve sadece kayan pencereyle değerlendirilir. Bütün veride ayarlanıp aynı veride ölçülen sonuç kabul edilmez.
5. **Ayrılmış dönem sabittir** (G-045). Final dönemi sabit bir tarihten başlar; her erişim kaydedilir. Sınır sadece yazılı bir kararla (`notlar/`) ileri alınır.
6. **Her sonuç izlenebilir.** Deney kaydında tanım, kod sürümü (git commit) ve veri özeti bulunur (G-049). Aynı sonuç aylar sonra yeniden üretilebilir.
7. **Veri zaman damgalıdır** (Faz 4). Makro veri ve haberler "o gün bilinen hâliyle" (point-in-time) saklanır; sonradan düzeltilen değerler geçmişe sızmaz.
8. **Dil modeli çıktısı sadece ileriye dönük test edilir** (`HEDEF.md` ilke 8).
