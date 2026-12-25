-- Site izni (G-1325). 002_uyeler.sql'den sonra çalıştırılır; yeniden çalıştırmak zararsızdır, verilmiş izinleri değiştirmez.
-- Kurulum: bulut/KURULUM.md. Testler: tests/test_bulut_site.py.
--
-- `site`: kişi siteye (app.velmast.com) girebilir ve sunucuda kendine ayrılan kutuyu alır. `onayli`dan ayrıdır: o yalnız veri
-- paketini açar, kutu ise sunucuda bellek tutar. İzni projeyi yöneten kişi panelde verir: Table Editor → uyeler → `site`.
-- Kişi kendi satırını okur, değiştiremez (002'deki kurallar yeni sütunu da kapsar).

alter table public.uyeler add column if not exists site boolean not null default false;

-- Sitenin kapısı (`vela.gate`) jetonsuz sorar; cevap yalnız evet ya da hayırdır. Kimlikler tahmin edilemez (KARARLAR G-1315).
create or replace function public.site_izni(kisi uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select u.site from public.uyeler u where u.kullanici = kisi), false)
$$;

revoke execute on function public.site_izni(uuid) from public, anon, authenticated;
grant execute on function public.site_izni(uuid) to anon;
