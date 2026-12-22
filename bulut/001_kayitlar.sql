-- Hesap ve ayar senkronu: bulut tablosu (G-941). Supabase → SQL Editor'a yapıştırılıp çalıştırılır; yeniden
-- çalıştırmak zararsızdır. Kurulum adımları: bulut/KURULUM.md. Testler: tests/test_bulut_tablosu.py.
--
-- Tek tablo: her satır bir kişinin bir kaydıdır (tür + anahtar → değer); yeni bir tür için tablo değişmez.
-- Güvenlik: herkes sadece kendi satırlarını okur ve yazar (RLS). Oturumsuz istek hiçbir şeye erişemez. Programdaki
-- anahtar (publishable key) herkesçe görülebilir sayılır; kişileri birbirinden ayıran bu dosyadaki kurallardır.

create table if not exists public.kayitlar (
  kullanici uuid not null default auth.uid() references auth.users (id) on delete cascade,
  tur text not null constraint kayitlar_tur check (tur ~ '^[a-z_]{1,30}$'),
  anahtar text not null constraint kayitlar_anahtar check (char_length(anahtar) between 1 and 200),
  -- json (jsonb değil): metin geldiği gibi saklanır, boyut sınırı programdakiyle aynı metni ölçer.
  deger json constraint kayitlar_deger check (octet_length(deger::text) <= 131072),
  surum bigint not null,
  silindi boolean not null default false,
  degisti timestamptz not null default now(),
  primary key (kullanici, tur, anahtar),
  -- Silinen kaydın satırı kalır (değeri kalmaz): diğer bilgisayarlar silindiğini böyle öğrenir.
  constraint kayitlar_silindi check (silindi = (deger is null))
);

-- Program "son gördüğüm sürümden yenileri ver" diye sorar.
create unique index if not exists kayitlar_surum on public.kayitlar (kullanici, surum);

alter table public.kayitlar enable row level security;

revoke all on table public.kayitlar from public, anon, authenticated;
grant select on table public.kayitlar to authenticated;
-- surum ve degisti yazılamaz (tetikleyici belirler), bir kaydın sahibi ve adı değiştirilemez, satır silinemez.
grant insert (tur, anahtar, deger, silindi) on table public.kayitlar to authenticated;
grant update (deger, silindi) on table public.kayitlar to authenticated;

drop policy if exists "Kendi kayitlarini okur" on public.kayitlar;
create policy "Kendi kayitlarini okur" on public.kayitlar for select to authenticated
  using ((select auth.uid()) = kullanici);

drop policy if exists "Kendine kayit ekler" on public.kayitlar;
create policy "Kendine kayit ekler" on public.kayitlar for insert to authenticated
  with check ((select auth.uid()) = kullanici);

drop policy if exists "Kendi kaydini degistirir" on public.kayitlar;
create policy "Kendi kaydini degistirir" on public.kayitlar for update to authenticated
  using ((select auth.uid()) = kullanici)
  with check ((select auth.uid()) = kullanici);

-- Her yazmada sürümü artırır ve kişi başı 2 MB sınırını uygular. Bir kişinin yazmaları sıraya girer: sürümler
-- atlanmadan görünür olur, yoksa "şu sürümden yenileri" sorusu geç biten bir yazmayı kaçırırdı.
create or replace function public.kayit_hazirla() returns trigger
language plpgsql set search_path = '' as $$
declare
  yeni bigint;
  eski bigint := 0;
  toplam bigint;
begin
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(new.kullanici::text, 0));
  -- Satır başına 100 bayt: sınır, çok sayıda boş kayıtla da aşılamasın.
  yeni := 100 + octet_length(new.anahtar) + coalesce(octet_length(new.deger::text), 0);
  if tg_op = 'UPDATE' then
    eski := 100 + octet_length(old.anahtar) + coalesce(octet_length(old.deger::text), 0);
  end if;
  select coalesce(max(k.surum), 0) + 1,
         coalesce(sum(100 + octet_length(k.anahtar) + coalesce(octet_length(k.deger::text), 0)), 0)
    into new.surum, toplam
    from public.kayitlar k where k.kullanici = new.kullanici;
  if yeni > eski and toplam - eski + yeni > 2 * 1024 * 1024 then -- küçülten yazma ve silme her zaman geçer
    raise exception 'Hesabın 2 MB sınırı doldu' using errcode = 'program_limit_exceeded', constraint = 'kayitlar_toplam';
  end if;
  new.degisti := now();
  return new;
end $$;

drop trigger if exists kayit_hazirla on public.kayitlar;
create trigger kayit_hazirla before insert or update on public.kayitlar
  for each row execute function public.kayit_hazirla();

-- Programın yazma yolu: [{"tur", "anahtar", "deger", "silindi", "surum"}, …]. `surum`: programın gördüğü son sürüm
-- (0: hiç görmedi). Bulutta daha yenisi varsa yazılmaz ('cakisma'): program önce onu alır. Buluttaki, programın
-- gördüğünden eskiyse (hesap yeniden açılmış, veritabanı yedekten dönmüş) yazılmaz ('sifirlandi'): program eşitleme
-- durumunu sıfırlayıp baştan eşitler. Bir kaydın reddi
-- diğerlerini durdurmaz. Yanıt aynı sırada döner; `surum` sütunu kaydın buluttaki sürümüdür.
create or replace function public.kayitlari_yaz(kayitlar json)
returns table (tur text, anahtar text, sonuc text, surum bigint, neden text)
language plpgsql security invoker set search_path = '' as $$
#variable_conflict use_column
declare
  kisi uuid := auth.uid();
  k json;
  v_silindi boolean;
  v_deger json;
  buluttaki bigint;
  gordugu bigint;
begin
  if kisi is null then
    raise exception 'Oturum yok' using errcode = 'insufficient_privilege';
  end if;
  if json_array_length(kayitlar) > 500 then
    raise exception 'Tek istekte en çok 500 kayıt' using errcode = 'program_limit_exceeded';
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(kisi::text, 0));
  for k in select e from json_array_elements(kayitlar) as t (e) loop
    tur := null; anahtar := null; neden := null; buluttaki := null;
    begin
      tur := k ->> 'tur';
      anahtar := k ->> 'anahtar';
      v_silindi := coalesce((k ->> 'silindi')::boolean, false);
      v_deger := case when v_silindi then null else k -> 'deger' end;
      buluttaki := (select b.surum from public.kayitlar b
                    where b.kullanici = kisi and b.tur = k ->> 'tur' and b.anahtar = k ->> 'anahtar');
      gordugu := coalesce((k ->> 'surum')::bigint, 0);
      if gordugu > coalesce(buluttaki, 0) then
        sonuc := 'sifirlandi';
        surum := coalesce(buluttaki, 0);
      elsif buluttaki > gordugu then
        sonuc := 'cakisma';
        surum := buluttaki;
      elsif buluttaki is null then
        insert into public.kayitlar as b (tur, anahtar, deger, silindi)
          values (k ->> 'tur', k ->> 'anahtar', v_deger, v_silindi) returning b.surum into surum;
        sonuc := 'yazildi';
      else
        update public.kayitlar b set deger = v_deger, silindi = v_silindi
          where b.kullanici = kisi and b.tur = k ->> 'tur' and b.anahtar = k ->> 'anahtar'
          returning b.surum into surum;
        sonuc := 'yazildi';
      end if;
    exception
      when check_violation or program_limit_exceeded or not_null_violation then
        get stacked diagnostics neden = constraint_name;
        sonuc := 'reddedildi';
        surum := coalesce(buluttaki, 0);
      when data_exception then -- Postgres'in metne çeviremediği karakter (\u0000 gibi) ya da yanlış türde alan
        neden := 'okunamadi';
        sonuc := 'reddedildi';
        surum := 0;
    end;
    return next;
  end loop;
end $$;

-- "Hesabımı ve verimi sil": hesap silinince kayıtları da silinir (on delete cascade). Hesaplar tablosuna erişim
-- gerektiği için sahibinin yetkisiyle çalışır (security definer); sadece isteği yapanın kendi hesabını siler.
create or replace function public.hesabimi_sil() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then
    raise exception 'Oturum yok' using errcode = 'insufficient_privilege';
  end if;
  delete from auth.users where id = auth.uid();
end $$;

revoke execute on function public.kayit_hazirla(), public.kayitlari_yaz(json), public.hesabimi_sil()
  from public, anon, authenticated;
grant execute on function public.kayitlari_yaz(json), public.hesabimi_sil() to authenticated;
