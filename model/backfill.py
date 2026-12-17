import json,subprocess,re,math
from recent import R
T={9:"19:45",10:"19:45"}
for i in range(11,18):T[i]="22:00"
for i,t in zip(range(18,28),"14:30 17:00 17:00 17:00 18:35 19:30 22:00 16:00 16:00 18:30".split()):T[i]=t
for i,t in zip(range(28,38),"22:00 15:00 17:15 19:30 22:00 15:00 17:15 19:30 22:00 22:00".split()):T[i]=t
for i,t in zip(range(38,48),"21:45 16:00 19:00 21:45 13:30 16:00 19:00 21:45 19:30 21:45".split()):T[i]=t
for i,t in zip(range(51,60),"21:45 18:15 21:45 21:45 21:45 21:45 16:00 18:15 21:45".split()):T[i]=t
for i,t in zip(range(63,72),"21:30 16:30 16:30 16:30 16:30 16:30 19:30 16:30 18:30".split()):T[i]=t
LG={"ucl":"Champions League","en.1":"Premier League","es.1":"La Liga","it.1":"Serie A","fr.1":"Ligue 1","de.1":"Bundesliga"}
def short(n):
    n=re.sub(r'^(AFC|FC|SSC|AC|ACF|US|CA|RC|SC|TSG|SV 07|1\. FC|FSV) ','',n)
    n=re.sub(r' (FC|CF|AFC|Calcio|CFC|BC|UD|SCO|AC|OSC|Istanbul|Turin|Rome|Seville|Milano|San Sebastian)$','',n)
    return {"Inter":"Inter","Atletico Madrid":"Atlético Madrid","Real Betis":"Real Betis","Bayern Munich":"Bayern Munich","Racing Club De Lens":"Lens","Strasbourg Alsace":"Strasbourg","Stade Brest 29":"Brest","Stade Rennais":"Rennes","Olympique Marseille":"Marseille","Olympique Lyon":"Lyon","Deportivo de A Coruna":"Deportivo La Coruña","Paris Saint-Germain":"PSG","Borussia Monchengladbach":"Gladbach"}.get(n,n)
slug=lambda s:re.sub(r'[^a-z0-9]+','',s.lower())[:5]
def probs(lh,la,N=10):
    f=math.factorial;H=D=A=0
    for i in range(N+1):
        for j in range(N+1):
            v=math.exp(-lh)*lh**i/f(i)*math.exp(-la)*la**j/f(j)
            if i>j:H+=v
            elif i==j:D+=v
            else:A+=v
    t=H+D+A;return [round(100*H/t,1),round(100*D/t,1),round(100*A/t,1)]
days={};results=[]
for i,(d,lg,h,a,hg,ag) in enumerate(R):
    if i not in T: continue
    mid=f"{d}-{slug(h)}-{slug(a)}"
    days.setdefault(d,[]).append(dict(id=mid,t=T[i],lg=LG[lg],h=short(h),a=short(a),_h=h,_a=a))
    results.append(dict(id=mid,h=hg,a=ag))
out={}
for d,ms in sorted(days.items()):
    json.dump([list(r) for r in R if r[0]<d],open('/tmp/bf_recent.json','w'))
    json.dump([[m['id'],m['t'],m['_h'],m['_a'],[33,34,33]] for m in ms],open('/tmp/bf_today.json','w'))
    subprocess.run(['python3','model.py','--predict','--recent','/tmp/bf_recent.json','--today','/tmp/bf_today.json','--out','/tmp/bf_out.json','--asof',d],check=True,capture_output=True)
    o={x['id']:x for x in json.load(open('/tmp/bf_out.json'))}
    for m in ms:
        x=o[m['id']];m['lh']=x['lh'];m['la']=x['la'];m['p']=probs(x['lh'],x['la']);m['low']=min(x['nh'],x['na'])<10
        del m['_h'],m['_a']
    ms.sort(key=lambda m:m['t'])
    out[d]=dict(date=d,bt=True,matches=ms)
json.dump(out,open('backfill_days.json','w'),ensure_ascii=False)
json.dump(results,open('backfill_results.json','w'))
for d in out: print(d,len(out[d]['matches']),[ (m['h'],m['a'],m['low']) for m in out[d]['matches']][:3])
