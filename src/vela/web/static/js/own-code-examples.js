// "Kendi stratejini yaz" kutusunun hazır örnekleri (G-970): gün içi, gecelik, açılış ve takvim stratejileri; G-1222:
// kaldıraç, vadeli ve opsiyon katmanları (`vela/engine/layers.py`).
// G-1411: gün içinde gerçekleşen emirler (`vela/engine/orders.py`).
// Açılışta karar veren kod (zaman="gun_ici" ya da "acilis") bugünden sadece f.open'ı görür; gerisi f.dun ve g.dun'dan.
// tests/test_own_code_examples.py her örneği çalıştırır ve geleceğe bakmadığını denetler. Yorum satırları code-notes.js ile çevrilir.

// Menüdeki başlıklar; örneğin `group`u bunlardan biridir.
export const EXAMPLE_GROUPS = ['İşlem zamanı ve takvim', 'Kaldıraç, vadeli ve opsiyon', 'Stop, kâr al ve limit emir'];

export const OWN_CODE_EXAMPLES = [
  { group: 0, name: 'Gün içi: her sabah açılışta al, kapanışta sat', code: `# Her gün açılışta alır, aynı gün kapanışta satar
@strateji(ad="Gün içi her gün", zaman="gun_ici")
def gun_ici(f, g, p):
    return f.open > 0
` },
  { group: 0, name: 'Açılış boşluğu: dünden düşük açılırsa al, kapanışta sat', code: `# Dünkü kapanıştan en az yüzde kadar aşağı açılırsa açılışta alır, aynı gün kapanışta satar
@strateji(ad="Açılış boşluğu", parametreler={"yuzde": 2.0}, zaman="gun_ici")
def bosluk(f, g, p):
    return f.open < f.dun.close * (1 - p.yuzde / 100)
` },
  { group: 0, name: 'Açılış boşluğu: düşük açılışta al, birkaç gün tut', code: `# Yükselen trendde aşağı boşlukla açılınca alır; açılış dünkü 5 günlük ortalamanın üstüne çıkınca açılışta satar
@strateji(ad="Boşluk ve toparlanma", parametreler={"yuzde": 2.0, "trend": 200, "cikis": 5}, zaman="acilis")
def toparlanma(f, g, p):
    giris = (f.open < f.dun.close * (1 - p.yuzde / 100)) & (f.dun.close > g.dun.sma(p.trend))
    return giris, f.open > g.dun.sma(p.cikis)
` },
  { group: 0, name: 'Gecelik: kapanışta al, ertesi sabah sat', code: `# Yükselen trendde her kapanışta alır, ertesi gün açılışta satar
@strateji(ad="Gecelik", parametreler={"trend": 200}, zaman="gecelik")
def gecelik(f, g, p):
    return f.close > g.sma(p.trend)
` },
  { group: 0, name: 'Haftanın günü: seçilen günün sabahı al, akşamı sat', code: `# gun: 0 pazartesi, 1 salı, 2 çarşamba, 3 perşembe, 4 cuma
@strateji(ad="Haftanın günü", parametreler={"gun": 0}, zaman="gun_ici")
def haftanin_gunu(f, g, p):
    return pd.Series(f.open.index.dayofweek == p.gun, index=f.open.index)
` },
  { group: 0, name: 'Ay dönümü: ay sonunda al, ay başında sat', code: `# Ayın "al" gününden sonra kapanışta alır, yeni ayın "sat" gününden sonra kapanışta satar
@strateji(ad="Ay dönümü", parametreler={"al": 27, "sat": 4})
def ay_donumu(f, g, p):
    gun = pd.Series(f.close.index.day, index=f.close.index)
    return gun >= p.al, (gun >= p.sat) & (gun < p.al)
` },
  { group: 1, name: 'Kaldıraç: yükselen trendde 1,5 kat, düşende nakit', code: `# Fiyat uzun ortalamanın üstündeyken vadeliyle kaldıraçlı alış, altındayken nakit
@strateji(ad="Kaldıraçlı trend", parametreler={"trend": 200, "kat": 1.5})
def kaldirac(f, g, p):
    icerde = f.close > g.sma(p.trend)
    return vadeli(p.kat * icerde, teminat=10)
` },
  { group: 1, name: 'Oynaklığa göre kaldıraç: sakinken çok, dalgalıyken az', code: `# Pozisyon = hedef oynaklık / son oynaklık; en çok tavan kadar kaldıraç, 20 günde bir ayarlanır
@strateji(ad="Oynaklık hedefi", parametreler={"hedef": 15, "gun": 20, "tavan": 2.0})
def oynaklik_hedefi(f, g, p):
    kat = (p.hedef / g.hv(p.gun)).clip(0, p.tavan)
    ayar_gunu = pd.Series(range(len(kat)), index=kat.index) % 20 == 0
    return vadeli(kat.where(ayar_gunu).ffill())
` },
  { group: 1, name: 'Korunma, vadeli: riskli dönemde yarısını kapat', code: `# Hep içeride; fiyat uzun ortalamanın altına inince pozisyonun bir kısmı kadar vadeli açığa satılır
@strateji(ad="Vadeliyle korunma", parametreler={"trend": 200, "pay": 0.5})
def vadeli_korunma(f, g, p):
    riskli = f.close < g.sma(p.trend)
    return [spot(1.0), vadeli(-p.pay * riskli)]
` },
  { group: 1, name: 'Korunma, opsiyon: riskli dönemde satım opsiyonu al', code: `# Hep içeride; oynaklık yüksekken kaybı sınırlayan satım opsiyonu (put) alınır, vade dolunca yenilenir
@strateji(ad="Opsiyonla korunma", parametreler={"esik": 20, "kullanim": 95})
def opsiyon_korunma(f, g, p):
    riskli = g.hv(20) > p.esik
    return [spot(1.0), opsiyon("satim", kullanim=p.kullanim, vade=30, kosul=riskli)]
` },
  { group: 1, name: 'Yaka: satım opsiyonu al, parasını alım opsiyonu satarak çıkar', code: `# Kayıp alttan, kazanç üstten sınırlanır; satılan alım opsiyonunun primi korumanın bir kısmını öder
@strateji(ad="Yaka", parametreler={"alt": 95, "ust": 105})
def yaka(f, g, p):
    return [spot(1.0),
            opsiyon("satim", kullanim=p.alt, vade=30),
            opsiyon("alim", kullanim=p.ust, vade=30, adet=-1)]
` },
  { group: 1, name: 'Hazır kuralını koru: giriş ve çıkış + opsiyon', code: `# konum(giriş, çıkış) koşulları 1/0 serisine çevirir; pozisyondayken satım opsiyonu da tutulur
@strateji(ad="Korumalı trend", parametreler={"hizli": 50, "yavas": 200})
def korumali(f, g, p):
    icerde = konum(g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas))
    return [spot(icerde), opsiyon("satim", kullanim=95, vade=30, kosul=icerde > 0)]
` },
  { group: 2, name: 'Trend: gün içi zarar kes ve kâr al', code: `# Yükselen trendde alır; gün içinde zarar kes ya da kâr al seviyesine gelince çıkar
@strateji(ad="Stoplu trend", parametreler={"hizli": 20, "yavas": 100, "stop": 5.0, "kar": 15.0})
def stoplu_trend(f, g, p):
    ustte = g.sma(p.hizli) > g.sma(p.yavas)
    return ustte, ~ustte, emir(stop=p.stop, kar_al=p.kar)
` },
  { group: 2, name: 'Kırılım: oynaklığa göre takip eden stop', code: `# Son günlerin zirvesi aşılınca alır; stop fiyatla birlikte yükselir, uzaklığı ATR'nin katıdır
@strateji(ad="Kırılım ve takip eden stop", parametreler={"gun": 50, "kat": 3.0})
def kirilim(f, g, p):
    zirve = f.close.rolling(p.gun).max().shift(1)
    return f.close > zirve, None, emir(takip=100 * p.kat * g.atr(14) / f.close)
` },
  { group: 2, name: 'Limitli giriş: düşüşte daha ucuzdan al', code: `# RSI düşükken kapanışın biraz altına alış emri bırakır; toparlanınca ya da zarar kesle çıkar
@strateji(ad="Limitli dip alımı", parametreler={"rsi": 35, "cikis": 55, "indirim": 1.0, "stop": 6.0})
def dip_alimi(f, g, p):
    rsi = g.rsi(14)
    return rsi < p.rsi, rsi > p.cikis, emir(limit=p.indirim, limit_gun=3, stop=p.stop)
` },
  { group: 2, name: 'Gün içi: boşlukta al, stop ya da kapanışta çık', code: `# Dünkü kapanıştan aşağı açılınca alır; stop çalışmazsa aynı gün kapanışta satar
@strateji(ad="Stoplu boşluk", parametreler={"yuzde": 1.0, "stop": 1.5}, zaman="gun_ici")
def stoplu_bosluk(f, g, p):
    return f.open < f.dun.close * (1 - p.yuzde / 100), emir(stop=p.stop)
` },
];
