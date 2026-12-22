# Bulut kurulumu (Supabase)

Bir kez, projeyi açan kişi yapar. Panel yazıları İngilizce.

1. [supabase.com/dashboard](https://supabase.com/dashboard) → ücretsiz hesap → **New project**. Bölge: **Central EU (Frankfurt), eu-central-1**. Bölge sonradan değişmez.
   Veritabanı şifresini şifre yöneticinde sakla; program onu kullanmaz.
2. **SQL Editor** → `001_kayitlar.sql` dosyasının tamamını yapıştır → **Run**. Yeniden çalıştırmak zararsızdır.
3. **Authentication → Sign In / Providers** → **Allow new users to sign up** kapalı. Hesapları sadece sen açarsın.
4. Kişi eklemek: **Authentication → Users → Add user → Create new user**; "Auto confirm user?" açık kalsın.
5. Programda iki değer durur (`src/vela/sync/account.py`): proje adresi ve **publishable** anahtar (`sb_publishable_…`). İkisi de gizli değildir; kişileri
   ayıran, tablodaki kurallardır.

## Veri paketi: giriş yapan anahtar girmesin (G-983)

`veri.ts` işlevi giriş yapmış kişiye gizli veri deposundan süreli indirme bağlantısı verir. Depo anahtarı sadece Supabase'de durur.

1. GitHub → **Settings → Developer settings → Fine-grained tokens → Generate new token**. Depo: sadece `vela-veri`; izin: sadece **Contents: Read-only**.
2. Supabase → **Edge Functions → Secrets** → ad `VERI_DEPOSU_ANAHTARI`, değer bu anahtar → **Save**. Başka hiçbir yere yazılmaz.
3. **Edge Functions → Deploy a new function → Via Editor**: ad `veri`, içerik `veri.ts` dosyasının tamamı → **Deploy**.
4. İşlevin ayarlarında **Verify JWT with legacy secret** kapalı: jetonu işlevin kendisi hesap sunucusuna sorar.

Anahtarın süresi dolunca programda "Sunucudaki veri anahtarının süresi dolmuş" yazar: 1. ve 2. adım yeni anahtarla yinelenir. `veri.ts` değişirse 3. adım yinelenir.

## Yazılmayacaklar

**Secret** anahtar (`sb_secret_…`), eski `service_role` anahtarı ve veritabanı şifresi bütün kuralları atlar: programa, depoya
ya da sohbete yazılmaz.

Tablo değişirse yeni bir dosya eklenir (`002_…sql`); çalıştırılmış dosya değiştirilmez.
