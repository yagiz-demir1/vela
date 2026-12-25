-- Doğum tarihi (G-1536). 003_site.sql'den sonra, onu soran program sürümü yayımlanmadan ÖNCE çalıştırılır; yeniden çalıştırmak
-- zararsızdır. Kurulum: bulut/KURULUM.md. Testler: tests/test_bulut_dogum.py.
--
-- Kişi yalnız kendi tarihini okur (002'deki kural yeni sütunu da kapsar), projeyi yöneten panelde görür. Hesap silinince o da silinir.
-- Boş olabilir: eski sürümler sormadan hesap açar, program eksik tarihi sonra sorar. Kişi bir kez yazar; düzeltmeyi yönetici yapar.

alter table public.uyeler add column if not exists dogum date;

create or replace function public.dogum_yaz(tarih date) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then
    raise exception 'Oturum yok' using errcode = 'insufficient_privilege';
  end if;
  -- +1: kişinin saat dilimi sunucudan ileride olabilir. Yaş sınırı istenirse yeri burasıdır.
  if tarih is null or tarih < date '1900-01-01' or tarih > current_date + 1 then
    raise exception 'Doğum tarihi geçerli değil' using errcode = 'check_violation';
  end if;
  update public.uyeler set dogum = tarih where kullanici = auth.uid() and dogum is null;
end $$;

revoke execute on function public.dogum_yaz(date) from public, anon, authenticated;
grant execute on function public.dogum_yaz(date) to authenticated;
