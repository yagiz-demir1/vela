# Bulut kurulumu (Supabase)

Bir kez, projeyi açan kişi yapar. Panel yazıları İngilizce.

1. [supabase.com/dashboard](https://supabase.com/dashboard) → ücretsiz hesap → **New project**. Bölge: **Central EU (Frankfurt), eu-central-1**. Bölge sonradan değişmez.
   Veritabanı şifresini şifre yöneticinde sakla; program onu kullanmaz.
2. **SQL Editor** → `001_kayitlar.sql` dosyasının tamamını yapıştır → **Run**. Yeniden çalıştırmak zararsızdır.
3. **Authentication → Sign In / Providers** → **Allow new users to sign up** kapalı. Açmak için: "Üye olma" bölümü.
4. Programda iki değer durur (`src/vela/sync/account.py`): proje adresi ve **publishable** anahtar (`sb_publishable_…`). İkisi de gizli değildir; kişileri
   ayıran, tablodaki kurallardır.

## Veri paketi: giriş yapan anahtar girmesin (G-983)

`veri.ts` işlevi giriş yapmış ve onaylanmış kişiye gizli veri deposundan süreli indirme bağlantısı verir. Depo anahtarı sadece Supabase'de durur.

1. GitHub → **Settings → Developer settings → Fine-grained tokens → Generate new token**. Depo: sadece `vela-veri`; izin: sadece **Contents: Read-only**.
2. Supabase → **Edge Functions → Secrets** → ad `VERI_DEPOSU_ANAHTARI`, değer bu anahtar → **Save**. Başka hiçbir yere yazılmaz.
3. **Edge Functions → Deploy a new function → Via Editor**: ad `veri`, içerik `veri.ts` dosyasının tamamı → **Deploy**.
4. İşlevin ayarlarında **Verify JWT with legacy secret** kapalı: jetonu işlevin kendisi hesap sunucusuna sorar.

Anahtarın süresi dolunca programda "Sunucudaki veri anahtarının süresi dolmuş" yazar: 1. ve 2. adım yeni anahtarla yinelenir. `veri.ts` değişirse 3. adım yinelenir.

## Üye olma (G-1130)

Sıra önemli: kayıt açıldığında kapı çalışıyor olmalı, yoksa her yeni üye gizli veri paketini indirebilir.

1. **SQL Editor** → `002_uyeler.sql` dosyasının tamamı → **Run**. Var olan hesaplar onaylı, sonrakiler onaysız başlar.
2. **Edge Functions → veri → Code**: içeriği `veri.ts`'nin yeni hâliyle değiştir → **Deploy**.
3. Dene: onaylı hesapla veri iner (Ayarlar → Veri); **Table Editor → uyeler**'de `onayli` kapatılınca "Hesabın onay bekliyor" çıkar. Yeniden aç.
4. **Authentication → Sign In / Providers → Email** → **Confirm email** kapalı. Ücretsiz posta sunucusu saatte 2 e-posta ve yalnız proje ekibine
   yollar; açık kalırsa kimse üye olamaz.
5. Aynı sayfada **Allow new users to sign up** açık.

Onaylamak: kişi programındaki 8 karakterlik kodu sana yollar → **Table Editor → uyeler** → `kod` sütununda o satır → `onayli` açık. E-postaya bakarak
onaylama: adresin sahibi doğrulanmaz, başkası onun adresiyle hesap açmış olabilir.

- Şifre unutulursa e-postayla yenilenemez: **Authentication → Users**'da hesabı sil, kişi yeniden üye olsun. Bilgisayarındaki veri durur.
- Onay bekleyen 50 hesap birikirse yeni kayıt alınmaz; tanımadıklarını **Authentication → Users**'dan sil.

## Site izni (G-1325)

1. **SQL Editor** → `003_site.sql` dosyasının tamamı → **Run**. Kimsenin izni kendiliğinden açılmaz.
2. Siteye almak: kişi giriş sayfasında gördüğü 8 karakterlik kodu sana yollar → **Table Editor → uyeler** → `kod` sütununda o satır → `site` açık.
   Kişi yeniden giriş yapar. `onayli` ayrı izindir: masaüstü programa veri paketini açar, site için gerekmez.
3. Geri almak: `site` kapalı. Kişi en geç bir gün içinde çıkar; hemen çıkması için kapı yeniden başlatılır (`bulut/site/KURULUM.md`).

## Doğum tarihi (G-1536)

**SQL Editor** → `004_dogum.sql` dosyasının tamamı → **Run**. Tarihi soran program sürümü yayımlanmadan önce çalıştırılır: o sürüm `dogum`
sütununu okur, sütun yoksa onay durumunu gösteremez. Eski sürümler etkilenmez.

- Tarih **Table Editor → uyeler → `dogum`** sütunundadır. Üye bir kez yazar; yanlış yazılanı burada düzelt ya da boşalt (program yeniden sorar).
- Boş kalabilir: eski sürümle açılan hesapta tarih yoktur, üyeye program açılınca sorulur.

## Yazılmayacaklar

**Secret** anahtar (`sb_secret_…`), eski `service_role` anahtarı ve veritabanı şifresi bütün kuralları atlar: programa, depoya
ya da sohbete yazılmaz.

Tablo değişirse yeni bir dosya eklenir (`002_…sql`); çalıştırılmış dosya değiştirilmez.
