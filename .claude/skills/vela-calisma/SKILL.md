---
name: vela-calisma
description: Claude'un Vela deposunda iş yaparken izlediği düzen - kurulum, test komutu, ekran görüntüsü, öneri (PR), birleştirme ve Vela.exe sürümü. Bu depoda kod değiştiren, test çalıştıran ya da öneri açan/birleştiren her işte oku.
---

# Vela'da çalışma düzeni (Claude)

`AGENTS.md` (Gemini ajanı için yazıldı) burada da geçerlidir; bu dosya Claude'a özel ve onu tamamlar.
Yağız kod okumaz: ona kısa, objektif, adım adım yaz; her birleştirme için kart göster.

## 1. Kurulum (bulut thread'i)

```bash
python -m pip install -q -r requirements.txt -r requirements-test.txt -e .
```
`araclar/gelistirme_kurulum.sh` buluttaki Debian pip'inde pip yükseltirken düşebilir; yukarıdaki satır yeterli.
Projede depo adları: ana depo `yagiz-demir1/vela`, yedek `vela-yedek`. `strateji-lab*` eski adlardır,
onlarda çalışma (vekil yönlendirmeyi izlemez).

## 2. Testler

- Yerelde (13.12, Yağız onayı): `bash araclar/hizli_test.sh <dokunduğun alanın test dosyaları>`. Verdiğin dosyaları
  ve koruma testlerini çalıştırır (~1 dk). İlgili dosyalar: yeni yazdığın testler, değiştirdiğin modülün testleri
  (`grep -rl <modül adı> tests`), sayfayı değiştirdiysen o sayfanın `tests/tarayici` dosyası.
- Bütün testler GitHub'da: dalı it, öneriyi aç, `subscribe_pr_activity` ile izle ve sırayı bitir; sonuç ~2 dk'da
  gelir (`test.yml`: `test` 2, `tarayici` 3 makine, `VELA_TEST_PARCASI="1/3"`). Bulut oturumunda aynı testler
  ~5 dk sürer ve 4 çekirdeği doldurur: tam testi yerelde sadece GitHub'a erişemiyorsan ya da öneri açmadan
  bütününü görmen gerekiyorsa çalıştır (`python -m pytest -n auto --dist worksteal`).
- GitHub'da düşen testi yerelde tek başına çalıştırıp düzelt, it; yeşil olmadan birleştirme kartı gösterme.
- `sembol-kontrol` (gerçek Yahoo) öneride sadece `veri/semboller.csv` ya da `src/vela/data/**` değişince ve her gün
  çalışır; `web/app.py`'de mum/fiyat yolunu değiştirdiysen öneri dalında elle çalıştır.
- Kontrol betikleri ayrı: `python -m pytest .github/kontrol -q`.
- Düşen testi önce tek başına yeniden çalıştır; tarayıcı testlerinde ara sıra düşme genelde sayfanın bir
  `await`'ten sonra DOM'a yazmasıdır: sayfa kodunu düzelt ya da çizimi bekle; `page.route` ile cevabı
  bekleterek tekrarla. Testi zayıflatma.
- Testler gerçek Yahoo'ya gitmez. Bulut Yahoo, KAP, Wikipedia gibi kaynaklara çıkamaz: canlı kaynak denemesi
  için öneri dalında ilgili iş akışını (`sembol-kontrol`, `endeks-guncelle`, `makro-veri`) çalıştır ya da
  Yağız'ın bilgisayarında dene (KAP'ı sık sorgulama, engelliyor).

## 3. Ekran görüntüsü

`tests/tarayici` altındaki betikler çizimleri `./veri/cizimler.json`'a yazar: `VELA_CIZIM_DOSYASI`'nı geçici
dosyaya ver. `git add -A`'dan önce `git status` bak. Görüntüleri `/mnt/project-files/vela-ekran/`'a koy.

## 4. Öneri (PR) ve birleştirme

1. Dal: thread'in verdiği `claude/...` dalı. Birleşmiş dalı zorla yazma; yeni `claude/<konu>-<zaman>` dalı aç.
2. Her öneri `notlar/` altına bir yeni dosya ekler (`notlar/README.md`); ilerleme ve karar aynı nottadır. `KARARLAR.md`'ye,
   `arsiv/`'e ya da `BACKLOG.md`'ye biten iş yazma: ortak dosyaya eklenen satır bütün açık önerileri çakıştırır.
3. GitHub'daki testler yeşilken birleştirme kartından önce `/code-review` becerisini çalıştır, bulguları düzelt.
4. Yağız'a kart: "Evet, birleştir ve yayımla" / "Evet, sürüm çıkarmadan birleştir" / "Bekle".
5. Birleştirme (squash): `gh api -X PUT repos/yagiz-demir1/vela/pulls/<n>/merge -f merge_method=squash -f commit_title="<başlık> (#<n>)"`.
   - `src/**`, `veri/semboller.csv`, `veri/faiz|makro/**`, `requirements*.txt` gibi dosyalar değişen her ana dal
     birleşmesi `windows-exe.yml` ile yeni Vela.exe sürümü yayımlar (tam liste iş akışının `paths` kısmında).
   - Sürüm istenmiyorsa başlığa `[skip ci]` ekle; o zaman hiçbir iş akışı çalışmaz, değişiklik sonraki sürümle gider.
6. Paralel thread'ler `app.py`, `app.css`, `sunucu.py`'yi sık değiştirir: çakışmalar genelde sona ekleme;
   iki tarafı da koru. Birleştirme yarımken `git stash` kullanma (MERGE_HEAD kaybolur).
7. Dal silme Claude'a kapalı; depo birleşen dalları kendisi siler.

## 5. Yağız'ın kalıcı tercihleri

- Grafiğe eklenen yeni katmanlar varsayılan olarak kapalı gelir; düğmeyle açılır, seçim saklanır.
- Şirket adları kısaltılır ("…"), alt satıra kaydırılmaz.
- Uygulama açılış hızı (~24 sn) şimdilik konu değil; istemedikçe uğraşma.
- Gemini kodlama ajanı ve kaynak koddan Windows kurulumu 13.12'de silindi (G-672, bkz. `arsiv/KARARLAR.md`); geri getirme.
