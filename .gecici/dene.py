import re,sys,json,html,urllib.request
H={"User-Agent":"Mozilla/5.0 (compatible; vela/1.0; +https://github.com/yagiz-demir1/vela)","Accept":"*/*"}
def g(u):
  with urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=30) as r:return r.read().decode('utf-8','replace')
t=g('https://www.boj.or.jp/en/index.htm')
for w in('Next Monetary','at around'):
  i=t.find(w);print('BOJ',repr(t[max(0,i-300):i+500]))
t=g('https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate')
i=t.find('Current Bank Rate');print('BOE',repr(t[max(0,i-200):i+700]))
for off in(0,50):
  d=json.loads(g(f'https://api.beta.ons.gov.uk/v1/search/releases?query=%22Consumer+price+inflation%2C+UK%22&release-type=type-upcoming&limit=50&offset={off}'))
  for r in d['releases']:
    x=r['description']
    if 'Consumer price inflation, UK' in x['title'] or 'onsumer price inflation, UK' in x['title']:print('ONS',json.dumps({**r,'highlight':None})[:500])
for u in('https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261029~x.en.html',):
  pass
l=g('https://www.ecb.europa.eu/press/govcdec/mopo/2026/html/index_include.en.html')
for u in re.findall(r'href="(/press/pr/date/2026/html/ecb\.mp[^"]*\.en\.html)"\s*>',l):
  s=re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',html.unescape(g('https://www.ecb.europa.eu'+u))))
  print('ECB',u,[s[max(0,m.start()-60):m.start()+230] for m in re.finditer(r'interest rates? on the deposit facility',s)][:2])
