import re,sys,urllib.request,concurrent.futures as f
sys.path.insert(0,'src')
from vela.data import download
H={"User-Agent":"Mozilla/5.0 (compatible; vela/1.0; +https://github.com/yagiz-demir1/vela)","Accept":"text/html,application/json,text/calendar,text/csv,*/*"}
U={
'bis':'https://stats.bis.org/api/v1/data/WS_CBPOL/D.TR?format=csv&startPeriod=2026-12-01&detail=dataonly',
'bis2':'https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.TR?format=csv&startPeriod=2026-12-01',
'fedU':'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU&cosd=2026-12-01',
'fedL':'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARL&cosd=2026-12-01',
'fred10':'https://fred.stlouisfed.org/releases/calendar?rid=10&y=2027','fred50':'https://fred.stlouisfed.org/releases/calendar?rid=50&y=2027','fred50_25':'https://fred.stlouisfed.org/releases/calendar?rid=50&y=2025','fred10_24':'https://fred.stlouisfed.org/releases/calendar?rid=10&y=2024',
'ecbdfr':'https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?format=csvdata&detail=dataonly&startPeriod=2026-12-10',
'ecblist':'https://www.ecb.europa.eu/press/govcdec/mopo/2026/html/index_include.en.html',
'ecbpr':'https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261217~97b834c192.en.html',
'boe':'https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Dec/2026&Dateto=now&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N',
'boecur':'https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate',
'boehist':'https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp',
'boj':'https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/index.htm','bojdisc':'https://www.boj.or.jp/en/statistics/boj/other/discount/discount.htm','boj_mpm':'https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm','bojtop':'https://www.boj.or.jp/en/index.htm','bojcdf':'https://www.boj.or.jp/en/mopo/measures/mkt_ope/oth/index.htm',
'tuik27':'https://www.tuik.gov.tr/Kurumsal/GetYillikHaberBulteniListesi?yil=2027','tuik26':'https://www.tuik.gov.tr/Kurumsal/GetYillikHaberBulteniListesi?yil=2026',
'ons':'https://www.ons.gov.uk/releasecalendar?query=consumer%20price%20inflation&release-type=type-upcoming','onsapi':'https://api.beta.ons.gov.uk/v1/search/releases?query=consumer+price+inflation&release-type=type-upcoming&limit=50',
'blsics':'https://www.bls.gov/schedule/news_release/bls.ics','blscpi':'https://www.bls.gov/schedule/news_release/cpi.htm',
}
def g(k):
  try:
    with urllib.request.urlopen(urllib.request.Request(U[k],headers=H),timeout=30) as r:return k,r.status,r.read().decode('utf-8','replace')
  except Exception as e:return k,'HATA',str(e)
T={}
with f.ThreadPoolExecutor(8) as p:
  for k,s,t in p.map(g,U):T[k]=t;print('##',k,s,len(t))
tx=lambda t:re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',re.sub(r'(?s)<(script|style).*?</\1>','',t)))
def near(k,pat,n=400,m=3):
  s=tx(T[k]);print('==',k)
  for x in list(re.finditer(pat,s))[:m]:print('  ',s[max(0,x.start()-100):x.start()+n])
for k in('bis','bis2','fedU','fedL','ecbdfr','boe','onsapi'):print('==',k,T[k][:900])
near('fred10','2027',600);near('fred50','2027',600);near('fred50_25','2025',900,2);near('fred10_24','2024',600,2)
near('ecbpr','deposit facility',500);near('boecur','Current|Next due|Bank Rate',250,5);near('boehist','Rate',500,3)
near('boj','2026',900,2);near('bojdisc','Discount',900,3);near('bojtop','olicy rate|call rate|1\.5',300,4)
print(re.findall(r'<a[^>]*href="([^"]*)"',T['boj'])[-60:]);print(re.findall(r'<dt isoDate="2026-1[0-9-]*".*?</dd>',T['ecblist'],re.S)[:2])
near('ons','2027',300,6);near('blsics','BEGIN',300,1);near('blscpi','2027',300,1)
import json
for k in('tuik26','tuik27'):
  try:
    d=json.loads(T[k]);print('==',k,{a:(len(b) if isinstance(b,list) else b) for a,b in d.items()})
    for a,b in d.items():
      if isinstance(b,list):
        r=[x for x in b if 'Tüketici Fiyat' in (x.get('adi')or'')];print(a,[(x.get('adi'),x.get('donemi'),x.get('gTarih')) for x in r][:4],[(x.get('adi'),x.get('donemi'),x.get('gTarih')) for x in r][-3:]);print('ornek',b[:1])
  except Exception as e:print(k,e,T[k][:300])
