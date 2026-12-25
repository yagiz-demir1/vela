"""Kapı (G-1315): sitenin tek adresine gelen kişiyi hesabıyla içeri alır ve yalnız kendi kutusuna iletir.

Ayrı, küçük bir servistir (`python -m vela.gate`, kurulum: `bulut/site/KURULUM.md`). Program kutuda çalışır ve giriş sormaz;
kimliği denetleyen tek yer burasıdır.

- `session.py`: imzalı oturum çerezi ve bitirilen oturumlar.
- `access.py`: site izni (günde bir yeniden sorulur) ve deneme sınırı.
- `pages.py`: giriş, üye olma ve bekleme sayfaları.
- `app.py`: isteği karşılar; `/kapi/…` adreslerini kendi cevaplar, ötekileri kişinin kutusuna iletir.

Kapının Docker'a erişimi yoktur: kutusu olmayan kişi için bir istek dosyası yazar, kutuyu sunucudaki ayrı görev açar.
Şifre Supabase'e sorulur; şifre ve hesap jetonları günlüğe ya da diske yazılmaz, girişten sonra bellekte de tutulmaz.
"""
