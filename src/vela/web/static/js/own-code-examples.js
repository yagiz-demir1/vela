// "Kendi stratejini yaz" kutusunun hazır örnekleri (G-970): gün içi, gecelik, açılış ve takvim stratejileri.
// Açılışta karar veren kod (zaman="gun_ici" ya da "acilis") bugünden sadece f.open'ı görür; gerisi f.dun ve g.dun'dan.
// tests/test_own_code_examples.py her örneği çalıştırır ve geleceğe bakmadığını denetler. Kodun içi çevrilmez.

export const OWN_CODE_EXAMPLES = [
  { name: 'Gün içi: her sabah açılışta al, kapanışta sat', code: `# Her gün açılışta alır, aynı gün kapanışta satar
@strateji(ad="Gün içi her gün", zaman="gun_ici")
def gun_ici(f, g, p):
    return f.open > 0
` },
  { name: 'Açılış boşluğu: dünden düşük açılırsa al, kapanışta sat', code: `# Dünkü kapanıştan en az yüzde kadar aşağı açılırsa açılışta alır, aynı gün kapanışta satar
@strateji(ad="Açılış boşluğu", parametreler={"yuzde": 2.0}, zaman="gun_ici")
def bosluk(f, g, p):
    return f.open < f.dun.close * (1 - p.yuzde / 100)
` },
  { name: 'Açılış boşluğu: düşük açılışta al, birkaç gün tut', code: `# Yükselen trendde aşağı boşlukla açılınca alır; açılış dünkü 5 günlük ortalamanın üstüne çıkınca açılışta satar
@strateji(ad="Boşluk ve toparlanma", parametreler={"yuzde": 2.0, "trend": 200, "cikis": 5}, zaman="acilis")
def toparlanma(f, g, p):
    giris = (f.open < f.dun.close * (1 - p.yuzde / 100)) & (f.dun.close > g.dun.sma(p.trend))
    return giris, f.open > g.dun.sma(p.cikis)
` },
  { name: 'Gecelik: kapanışta al, ertesi sabah sat', code: `# Yükselen trendde her kapanışta alır, ertesi gün açılışta satar
@strateji(ad="Gecelik", parametreler={"trend": 200}, zaman="gecelik")
def gecelik(f, g, p):
    return f.close > g.sma(p.trend)
` },
  { name: 'Haftanın günü: seçilen günün sabahı al, akşamı sat', code: `# gun: 0 pazartesi, 1 salı, 2 çarşamba, 3 perşembe, 4 cuma
@strateji(ad="Haftanın günü", parametreler={"gun": 0}, zaman="gun_ici")
def haftanin_gunu(f, g, p):
    return pd.Series(f.open.index.dayofweek == p.gun, index=f.open.index)
` },
  { name: 'Ay dönümü: ay sonunda al, ay başında sat', code: `# Ayın "al" gününden sonra kapanışta alır, yeni ayın "sat" gününden sonra kapanışta satar
@strateji(ad="Ay dönümü", parametreler={"al": 27, "sat": 4})
def ay_donumu(f, g, p):
    gun = pd.Series(f.close.index.day, index=f.close.index)
    return gun >= p.al, (gun >= p.sat) & (gun < p.al)
` },
];
