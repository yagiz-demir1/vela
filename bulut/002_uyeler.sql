-- Üyelik ve onay (G-1130). 001_kayitlar.sql'den sonra, "veri" işlevinin yeni hâli ve herkese açık kayıt AÇILMADAN ÖNCE
-- çalıştırılır; yeniden çalıştırmak zararsızdır. Kurulum: bulut/KURULUM.md. Testler: tests/test_bulut_uyeler.py.
--
-- Herkes hesap açabilir, ama gizli veri paketini yalnız onaylı hesap alır (bulut/veri.ts bu tabloya bakar). Onayı projeyi
-- yöneten kişi panelde verir: Table Editor → uyeler → `onayli`. Bu dosya ilk çalıştığında var olan hesaplar onaylı sayılır.
-- E-postanın sahibi doğrulanmadığı için onay e-postaya değil, kişinin programında gördüğü koda bakılarak verilir.

do $$
begin
  if to_regclass('public.uyeler') is null then
    create table public.uyeler (
      kullanici uuid primary key references auth.users (id) on delete cascade,
      eposta text,
      kod text generated always as (upper(left(kullanici::text, 8))) stored,
      onayli boolean not null default false,
      olustu timestamptz not null default now()
    );
    insert into public.uyeler (kullanici, eposta, onayli) select id, email, true from auth.users;
  end if;
end $$;

alter table public.uyeler enable row level security;
revoke all on table public.uyeler from public, anon, authenticated;
grant select on table public.uyeler to authenticated; -- yazma izni yok: kimse kendini onaylayamaz

drop policy if exists "Kendi uyeligini okur" on public.uyeler;
create policy "Kendi uyeligini okur" on public.uyeler for select to authenticated
  using ((select auth.uid()) = kullanici);

-- Yeni hesap onaysız başlar. Onay bekleyen 50 hesap birikince yeni kayıt alınmaz: otomatik açılan hesaplar ücretsiz
-- veritabanını (500 MB, hesap başına 2 MB) dolduramasın. Bekleyenler silinince ya da onaylanınca kayıt yeniden açılır.
create or replace function public.uye_ekle() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('uyeler', 0));
  if (select count(*) from public.uyeler where not onayli) >= 50 then
    raise exception 'Onay bekleyen hesap sınırı doldu' using errcode = 'program_limit_exceeded';
  end if;
  insert into public.uyeler (kullanici, eposta) values (new.id, new.email);
  return new;
end $$;

revoke execute on function public.uye_ekle() from public, anon, authenticated;

drop trigger if exists uye_ekle on auth.users;
create trigger uye_ekle after insert on auth.users for each row execute function public.uye_ekle();
