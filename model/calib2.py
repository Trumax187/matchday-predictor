import json,math,numpy as np
exec(open('calib.py').read().split("# rho by likelihood")[0])
rho=0.22
from scipy.optimize import minimize
lg=lambda p:math.log(min(max(p,1e-4),1-1e-4)/(1-min(max(p,1e-4),1-1e-4)))
base={"1":"res","X":"res","2":"res","O15":"goals","O25":"goals","U35":"goals","BTTS":"btts","HS":"team","AS":"team","H15":"team","A15":"team","HT00":"half","HTU15":"half","HTX":"half"}
D={k:[] for k in base}
for lh,la,h,a,ht in preds:
    mk=markets(lh,la,rho)
    for k,g in base.items():
        p=mk[g][k]
        if g=="half":
            if not ht: continue
            y=HTF[k](ht[0],ht[1])
        else: y=FT[k](h,a)
        D[k].append((p,1 if y else 0))
cal={}
for k,arr in D.items():
    X=np.array([lg(p) for p,_ in arr]);Y=np.array([y for _,y in arr])
    def nll(v):
        p=1/(1+np.exp(-(v[0]*X+v[1])));p=np.clip(p,1e-9,1-1e-9);return -np.sum(Y*np.log(p)+(1-Y)*np.log(1-p))
    r=minimize(nll,[1,0]);cal[k]=[round(float(r.x[0]),3),round(float(r.x[1]),3)]
    raw=np.mean([p for p,_ in arr]);act=Y.mean()
    print(k,len(arr),cal[k],f'avg model {raw:.3f} actual {act:.3f}')
json.dump({"rho":rho,"keys":cal,"n":len(preds)},open('cal2.json','w'))
