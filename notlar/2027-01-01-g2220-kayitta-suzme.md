# G-2220, G-2221, G-2222 · Haber arşivi kaydederken süzer

31 Aralık'ta arşive 326 önemli satır girmişti; aslında 95 olaydı. Sebep hata değildi: modelin "önemli" dediği her başlık iki
kapanış boyunca arşivde duruyor, eleme sonra yapılıyordu. Artık sınıflanan başlık önce bekleme listesine
(`haber-basliklar-aday.csv`) girer; arşive yalnız kuraldan geçen olay, tek satırla geçer.

- **G-2220:** `headline_rule.judge` kayıt anında karar verir (kural modülün başında yazılı).
- **G-2221:** `event_topics`: modelin ayrı kimlik verdiği yakın olaylar ortak sözleriyle tek konuda toplanır; konudan günde en çok
  bir satır girer. Yeni model isteği yoktur.
- **G-2222:** İlk taramada kayıttaki son ayların satırları da listeye taşınıp aynı kuraldan geçer. Kayıtta hiç satırı kalmayan
  ay arşivin içerik listesinden çıkar. Sonradan seçilmiş eski ayların (2022–Kasım 2026) haberlerine dokunulmaz.

Ölçüm, 11.12.2026–01.01.2027 kaydı: tarama tarama oynatınca 31 Aralık 326 → 8 satır, öteki günler 0–12, toplam 105. Bugünkü kaydın
kopyasında ilk tarama 1.138 satırı 70'e indirdi, 358 satır listede bekledi.

## Karar: fiyat arşivden haber silmez, kaçanı ekler
G-1981'in "iki kapanış sonra oynatmayan çıkar" kuralının yerine geçer (`2026-12-28-g1980-dar-haber-arsivi.md`). Kayıt anında fiyat
bilinmez; ölçü haberin türü ve onu yazan kuruluş sayısıdır: ekonomi/şirket 5, piyasanın sert oynadığını yazan 3, savaş/gerilim 10
(konusu zaten girdiyse 15), resmî ekonomi duyurusu 1. İki kapanış sonra, girmemiş ama doğrudan söz ettiği piyasası oynamış olay eklenir.
Elenen seçenek: ekranda sonradan gizlemek; gereksiz satır yine kaydedilmiş olurdu.

## Kalan
- Sayılar ölçümün yapıldığı günlere bakılarak seçildi; Ocak sonunda yeni günlerde yeniden ölçülmeli.
- Konu toplama söz benzerliğine dayanır: İran, Hürmüz ve Husi haberleri ayrı konu kalabilir.
- Modelin yanlış tür ya da yanlış olay verdiği haber (ör. "politika" denen vergi haberi) kaçabilir.
