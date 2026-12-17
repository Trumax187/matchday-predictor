import sys,json,math,datetime as dt
import numpy as np
sys.argv=['model.py','--data','/tmp/of']
ns={}
exec(open('model.py').read(),ns)
fit=ns['fit'];matches=ns['matches'];C=ns['C'];strip=ns['strip']
# HT scores
HT={}
import glob
for f in glob.glob('/tmp/of/*.json'):
    d=json.load(open(f))
    for m in d.get('matches',[]):
        s=m.get('score')
        if isinstance(s,dict) and s.get('ht') and s.get('ft'):
            HT[(m['date'],C(strip(m['team1'])),C(strip(m['team2'])))]=s['ht']
F=[math.factorial(k) for k in range(11)]
def grid(lh,la,rho=0.0):
    ph=[math.exp(-lh)*lh**k/F[k] for k in range(11)];pa=[math.exp(-la)*la**k/F[k] for k in range(11)]
    g=[[ph[i]*pa[j] for j in range(11)] for i in range(11)]
    g[0][0]*=1-lh*la*rho;g[0][1]*=1+lh*rho;g[1][0]*=1+la*rho;g[1][1]*=1-rho
    t=sum(map(sum,g));return [[v/t for v in r] for r in g]
def markets(lh,la,rho):
    g=grid(lh,la,rho);S=lambda f:sum(g[i][j] for i in range(11) for j in range(11) if f(i,j))
    H=S(lambda i,j:i>j);D=S(lambda i,j:i==j);A=1-H-D
    hg=sum(g[0][j] for j in range(11));ag=sum(g[i][0] for i in range(11))  # P(home 0), P(away 0)
    h1=hg+sum(g[1][j] for j in range(11));a1=ag+sum(g[i][1] for i in range(11))
    f=.45;hh,ha=lh*f,la*f;t=hh+ha;e=math.exp(-t)
    dr=sum(math.exp(-hh)*hh**k/F[k]*math.exp(-ha)*ha**k/F[k] for k in range(9))
    return {"res":{"1":H,"X":D,"2":A},"dc":{"1X":H+D,"X2":A+D,"12":H+A},
     "goals":{"O15":S(lambda i,j:i+j>1),"O25":S(lambda i,j:i+j>2),"U25":S(lambda i,j:i+j<3),"U35":S(lambda i,j:i+j<4)},
     "btts":{"BTTS":S(lambda i,j:i>0 and j>0),"NB":S(lambda i,j:not(i>0 and j>0))},
     "team":{"HS":1-hg,"H15":1-h1,"HN":hg,"AS":1-ag,"A15":1-a1,"AN":ag},
     "half":{"HT00":e,"HTG":1-e,"HTU15":e*(1+t),"HTX":dr}}
FT={"1":lambda h,a:h>a,"X":lambda h,a:h==a,"2":lambda h,a:a>h,"1X":lambda h,a:h>=a,"X2":lambda h,a:a>=h,"12":lambda h,a:h!=a,"O15":lambda h,a:h+a>1,"O25":lambda h,a:h+a>2,"U25":lambda h,a:h+a<3,"U35":lambda h,a:h+a<4,"BTTS":lambda h,a:h>0 and a>0,"NB":lambda h,a:not(h>0 and a>0),"HS":lambda h,a:h>0,"H15":lambda h,a:h>1,"HN":lambda h,a:h==0,"AS":lambda h,a:a>0,"A15":lambda h,a:a>1,"AN":lambda h,a:a==0}
HTF={"HT00":lambda h,a:h+a==0,"HTG":lambda h,a:h+a>0,"HTU15":lambda h,a:h+a<2,"HTX":lambda h,a:h==a}
months=['2025-10-01','2025-11-01','2025-12-01','2026-01-01','2026-02-01','2026-03-01','2026-04-01','2026-05-01','2026-06-01']
preds=[]  # (lh,la,hg,ag,ht)
for k in range(len(months)-1):
    tr=[m for m in matches if m[0]<months[k]];te=[m for m in matches if months[k]<=m[0]<months[k+1] and m[1]!='uefa.cl']
    lam,_=fit(tr,dt.date.fromisoformat(months[k]))
    for m in te:
        try: lh,la=lam(m[2],m[3])
        except KeyError: continue
        preds.append((lh,la,m[4],m[5],HT.get((m[0],m[2],m[3]))))
    print(months[k],len(te),file=sys.stderr)
print('test games',len(preds))
# rho by likelihood of exact scores
best=None
for rho in np.arange(-0.2,0.31,0.02):
    ll=0
    for lh,la,h,a,_ in preds:
        g=grid(lh,la,rho);ll+=math.log(max(g[min(h,10)][min(a,10)],1e-12))
    if best is None or ll>best[1]:best=(round(float(rho),2),ll)
rho=best[0];print('rho',rho)
# collect per group
G={}
for lh,la,h,a,ht in preds:
    mk=markets(lh,la,rho)
    for grp,d in mk.items():
        for k,p in d.items():
            if grp=='half':
                if not ht:continue
                y=HTF[k](ht[0],ht[1])
            else: y=FT[k](h,a)
            G.setdefault(grp,[]).append((p,1 if y else 0))
from scipy.optimize import minimize
lg=lambda p:math.log(p/(1-p))
cal={}
def report(grp,ab):
    a,b=ab;rows=[]
    arr=G[grp]
    for lo,hi in [(.5,.6),(.6,.7),(.7,.8),(.8,.9),(.9,.97)]:
        sel=[(p,y) for p,y in arr if lo<=p<hi]
        if len(sel)<30:continue
        raw=np.mean([p for p,_ in sel]);act=np.mean([y for _,y in sel])
        calp=np.mean([1/(1+math.exp(-(a*lg(min(max(p,1e-4),1-1e-4))+b))) for p,_ in sel])
        rows.append(f'{lo:.0%}-{hi:.0%}: n={len(sel)} model {raw:.0%} -> calibrated {calp:.0%} | actual {act:.0%}')
    return rows
for grp,arr in G.items():
    X=np.array([lg(min(max(p,1e-4),1-1e-4)) for p,_ in arr]);Y=np.array([y for _,y in arr])
    def nll(v):
        z=v[0]*X+v[1];p=1/(1+np.exp(-z));p=np.clip(p,1e-9,1-1e-9)
        return -np.sum(Y*np.log(p)+(1-Y)*np.log(1-p))
    r=minimize(nll,[1,0]);cal[grp]=[round(float(r.x[0]),3),round(float(r.x[1]),3)]
    print(grp,len(arr),cal[grp]);print('\n'.join(report(grp,cal[grp])))
json.dump({'rho':rho,'groups':cal,'n':len(preds)},open('cal.json','w'))
