import sys; import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd
from alpha import lib
from alpha.exp_entradas import setup
m,r3,px,emp_ok,vix=setup()
idx=m.index
week_end=(pd.Series(idx,index=idx).groupby(idx.to_period("W")).transform("max")==idx).values
M=px.resample("ME").last()
dd15=(px<=px.cummax()*0.85)&emp_ok  # diario, pero evaluado semanalmente
fast=((px/px.shift(5)-1<=-0.06)|(px/px.shift(20)-1<=-0.10))
v30=(vix>=30).fillna(False)
def active(sig,H):
    a=np.zeros(len(idx),bool); t=0
    ev=np.where(sig.fillna(False).values&week_end)[0]
    for e in ev:
        s=e+1
        if s>=len(idx): break
        a[s+1:min(s+1+H,len(idx))]=True
    return a
def sim(A,w3=1/3,start="1955-01-01"):
    w=np.where(A,w3,0.0)
    r=(1-w)*m.values+w*r3.values
    ch=np.abs(np.diff(np.r_[0,w]))
    r=r-ch*lib.COST
    s=pd.Series(r,idx).loc[start:]; b=m.loc[start:]
    mt=lib.metrics(s,b,None); mb=lib.metrics(b,None,None)
    return mt["cagr"],mb["cagr"],mt["mdd"],mb["mdd"],mt["sharpe"],mb["sharpe"],A[idx>=pd.Timestamp(start)].mean(),(ch[idx>=pd.Timestamp(start)]>0).sum()/2/((idx[-1]-pd.Timestamp(start)).days/365.25)
combos={"solo_caida15_12m":active(dd15,252),
 "caida_rapida_3m":active(fast,63),
 "caida15+rapida":active(dd15,252)|active(fast,63),
 "caida15+rapida+vix30":active(dd15,252)|active(fast,63)|active(v30,63)}
rows=[]
for k,A in combos.items():
  for st in ("1955-01-01","1995-01-01","2016-12-01"):
    for w3 in (1/3,0.5):
      rows.append((k,st[:4],round(w3,2))+tuple(sim(A,w3,st)))
d=pd.DataFrame(rows,columns=["modelo","desde","w3","cagr","mkt","mdd","mkt_mdd","sharpe","mkt_sharpe","pct_tiempo","ops_anio"])
pd.set_option("display.width",250); print(d.round(3).to_string())
lib.count_trials("entradas_combo",len(combos))
