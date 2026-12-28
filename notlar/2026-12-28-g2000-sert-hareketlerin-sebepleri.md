# G-2000 · Etkiler: beş yılın her sert hareketi ve sebebi

Etkiler artık haberin olduğu günü değil, hissenin sert oynadığı günü de gösterir: olağanın çok dışındaki her gün ve 1–10 günlük her dönem
bir kutudur (`sharp_moves`), katmanı borsa, sektör ya da şirkettir. Birkaç günlük düşüş parçalara ayrılır: Commerzbank'ta 17–20 Kasım 2026
borsanın, 23–30 Kasım şirketin (UniCredit).

- **Şirketin sebebi hazır gelir** (`static/sirket-sebepleri.json.gz`, `company_reasons`): 1.352 hissenin 31.916 sert dönemi için o günlerin
  bütün GDELT başlıkları arandı. Açık başlıkları kural seçti, gerisi tek tek okundu. Bulunanın türü üç dilde yazılır (`sebep-turleri.json`), basının
  kendi başlığı ve bağlantısı açılan kutudadır. KAP bildirimi pakete girmez; program onu kullanıcının bilgisayarında eşler.
- **Bulunamayan söylenir**: "Şirkete özel sebep bulunamadı" (aynı günün borsa olayı ayrı kutudadır). Hiç okunmamış hisseye ve 26.12.2026'dan sonrasına bu denmez.
- **Borsa ve sektör**: haberi olmayan sert dönem "Borsa geneli düşüş" gibi yazılır. `piyasa-sebepleri.json` 62 günden 117 güne çıktı.

## Ölçüm
Şirket katmanındaki 31.916 dönemden sebebi yazılan, parantezde yalnız resmî bildirimi bilinen:

| ABD | Almanya | İngiltere | Japonya | BIST |
|---|---|---|---|---|
| %54 (+4) | %53 | %39 | %19 | %3 (+12 KAP) |

| 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|
| %28 (+5) | %38 (+5) | %43 (+4) | %37 (+5) | %33 (+5) |

Son dosyadan rastgele 100 sebep yeniden okundu: 2'si yanlıştı (kardeş şirketin bilançosu, başka şirketin haberi). İki kalıp ile henüz
açıklanmamış bilanço duyuruları bütün dosyada arandı, 76 sebep çıkarıldı.

## Karar: sebep yalnız başlık ya da özeti hareketi açıklıyorsa yazılır
Aynı gün haber çıkmış olması yetmez. Aynı sektörden benzerlerin en az %60'ı birlikte oynadıysa ve birinin sebebi sektörlükse öbürü de onu
alır, ama "Haberlere göre" değil "Yapay zekâ yorumu" diye (`sure` 0). Oranı yükseltmek için zayıf sebep yazılmadı.

## Kalan
- BIST'te küçük şirketlerin haberi GDELT'te yok; KAP geçmişinin sözleri de sert günleri ayırmıyor (denendi).
- 26.12.2026'dan sonraki hareketler okunmuyor: orada günlük paketin haberi, bilanço ve bildirim görünür; başlık basının dilindedir.
- Yeni haberin başlığını uygulamanın dilinde göstermek: ölçüldü (Aralık 2026'dan 11 olay × 2 dil). Aynı olayın öteki dildeki başlığı, iki özel
  ad ya da sayı ortaksa bulunuyor (22'de 7 doğru, 2 yanlış, 13 yok). Şirket haberinde yeterli; faiz, enflasyon gibi geneli için tür adı
  gerekir. Ayrı iş.
