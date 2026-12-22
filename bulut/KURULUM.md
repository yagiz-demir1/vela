# Bulut kurulumu (Supabase)

Bir kez, projeyi açan kişi yapar. Panel yazıları İngilizce.

1. [supabase.com/dashboard](https://supabase.com/dashboard) → ücretsiz hesap → **New project**. Bölge: **Central EU (Frankfurt), eu-central-1**. Bölge sonradan değişmez.
   Veritabanı şifresini şifre yöneticinde sakla; program onu kullanmaz.
2. **SQL Editor** → `001_kayitlar.sql` dosyasının tamamını yapıştır → **Run**. Yeniden çalıştırmak zararsızdır.
3. **Authentication → Sign In / Providers** → **Allow new users to sign up** kapalı. Hesapları sadece sen açarsın.
4. Kişi eklemek: **Authentication → Users → Add user → Create new user**; "Auto confirm user?" açık kalsın.
5. Programda iki değer durur (`src/vela/sync/account.py`): proje adresi ve **publishable** anahtar (`sb_publishable_…`). İkisi de gizli değildir; kişileri
   ayıran, tablodaki kurallardır.

**Secret** anahtar (`sb_secret_…`), eski `service_role` anahtarı ve veritabanı şifresi bütün kuralları atlar: programa, depoya
ya da sohbete yazılmaz.

Tablo değişirse yeni bir dosya eklenir (`002_…sql`); çalıştırılmış dosya değiştirilmez.
