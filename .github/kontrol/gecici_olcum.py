import io, urllib.request
import numpy as np, pandas as pd, yfinance as yf
from vela.data.loader import load_prices
KNOWN={"^GSPC":{1984:167.24,1985:211.28,1986:242.17,1987:247.08,1988:277.72,1989:353.40,1990:330.22,1991:417.09,1992:435.71,1993:466.45,1994:459.27,1995:615.93,1996:740.74,1997:970.43,1998:1229.23,1999:1469.25},
"^FTSE":{1984:1232.2,1985:1412.6,1986:1679.0,1987:1712.7,1988:1793.1,1989:2422.7,1990:2143.5,1991:2493.1,1992:2846.5,1993:3418.4,1994:3065.5,1995:3689.3,1996:4118.5,1997:5135.5,1998:5882.6,1999:6930.2},
"^N225":{1984:11542.60,1985:13113.32,1986:18701.30,1987:21564.00,1988:30159.00,1989:38915.87,1990:23848.71,1991:22983.77,1992:16924.95,1993:17417.24,1994:19723.06,1995:19868.15,1996:19361.35,1997:15258.74,1998:13842.17,1999:18934.34}}
for s in ["^GSPC","^FTSE","^N225","XU100.IS"]:
    d=yf.Ticker(s).history(start="1975-01-01",end="2004-01-01",auto_adjust=False)
    d.index=d.index.tz_localize(None).normalize()
    print("==",s,"ilk",d.index[0].date(),"satir",len(d),"tekrar",int(d.index.duplicated().sum()))
    c=d["Close"]; r=c.pct_change()
    for y,g in d.groupby(d.index.year):
        k=KNOWN.get(s,{}).get(y); rr=r[g.index]
        print(y,len(g),"son %.2f"%g.Close.iloc[-1],"bilinen",k,"" if k is None else "fark%% %.3f"%(100*(g.Close.iloc[-1]/k-1)),
              "ac=kap %.2f"%(g.Open==g.Close).mean(),"ac=dunkap %.2f"%(g.Open.round(2)==c.shift(1)[g.index].round(2)).mean(),"y=d %.2f"%(g.High==g.Low).mean(),"sifir %.3f"%(rr==0).mean(),"ac<=0 %d"%(g.Open<=0).sum(),
              "kap disi %d"%((g.Close>g.High*1.0001)|(g.Close<g.Low*0.9999)).sum(),"bosluk %d"%g.index.to_series().diff().dt.days.max() if len(g)>1 else "","vol %.4f"%rr.std(),"enb %s %.3f"%(rr.abs().idxmax().date(),rr[rr.abs().idxmax()]) if rr.notna().any() else "","hsonu %d"%(g.index.dayofweek>4).sum())
for fid,s in (("NIKKEI225","^N225"),):
    try:
        t=urllib.request.urlopen(urllib.request.Request("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+fid,headers={"User-Agent":"Mozilla/5.0"}),timeout=60).read().decode()
        f=pd.read_csv(io.StringIO(t)); f=pd.Series(pd.to_numeric(f.iloc[:,1],errors="coerce").values,index=pd.to_datetime(f.iloc[:,0])).dropna()["1975":"2003"]
        c=yf.Ticker(s).history(start="1975-01-01",end="2004-01-01",auto_adjust=False)["Close"]; c.index=c.index.tz_localize(None).normalize()
        j=pd.concat([f,c],axis=1,keys=["f","y"]); b=j.dropna(); e=(b.y/b.f-1).abs()
        print("FRED",s,"ortak",len(b),"%0.1 ustu",int((e>.001).sum()),"%1 ustu",int((e>.01).sum()),"sadece FRED",int(j.y.isna().sum()),"sadece Yahoo",int(j.f.isna().sum()))
        print((e>.001).groupby(b.index.year).sum().to_dict()); print(b[e>.001].head(15)); print("yalniz fred yil",j[j.y.isna()].groupby(lambda x:x.year).size().to_dict()); print("yalniz yahoo yil",j[j.f.isna()].groupby(lambda x:x.year).size().to_dict())
    except Exception as x: print("FRED",fid,x)
# gunluk ikinci kaynak: ETF/vadeli yok; endeksler arasi haftalik uyum
c=pd.concat({s:yf.Ticker(s).history(start="1984-01-01",end="2004-01-01",auto_adjust=False)["Close"].pipe(lambda x:x.set_axis(x.index.tz_localize(None).normalize())) for s in ["^GSPC","^DJI","^NDX","^FTSE","^GDAXI","^N225","^NYA","^FTAS","^OEX"]},axis=1)
w=np.log(c.resample("W-FRI").last()).diff()
for y in range(1985,2004): print(y,{s:round(w[s][str(y)].corr(w["^GSPC"][str(y)]),2) for s in w if s!="^GSPC"})
d=np.log(c[["^GSPC","^OEX","^NYA"]].dropna()).diff()
for y in range(1984,2004): print("gunluk",y,round(d["^GSPC"][str(y)].corr(d["^NYA"][str(y)]),3),round(d["^GSPC"][str(y)].corr(d["^OEX"][str(y)]),3))
