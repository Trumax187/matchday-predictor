import json, glob, math, re, unicodedata, difflib, sys, datetime as dt
import numpy as np
from scipy.optimize import minimize
import argparse
ap=argparse.ArgumentParser();ap.add_argument('--recent');ap.add_argument('--today');ap.add_argument('--out',default='today_model.json');ap.add_argument('--asof');ap.add_argument('--data',default='/tmp/of')
ap.add_argument('--standings');ap.add_argument('--form');ap.add_argument('--map',action='store_true');ap.add_argument('--backtest',action='store_true');ap.add_argument('--predict',action='store_true')
ARGS=ap.parse_args()
R=[tuple(x) for x in json.load(open(ARGS.recent))] if ARGS.recent else []
TODAY=[tuple(x) for x in json.load(open(ARGS.today))] if ARGS.today else []

LEAGUES=['en.1','en.2','es.1','es.2','it.1','it.2','de.1','de.2','fr.1','fr.2','pt.1','nl.1','at.1','tr.1']
STOP={'fc','cf','afc','sc','ac','ssc','calcio','fk','club','de','sad','cd','rc','ca','ud','sk','sv','tsg','vfb','vfl','bc','acf','us','as','ogc','rcd','sd','ogc','ss','1','07','04','05','29','1907','1899','1846','1848','balompie','futbol','football','sociedad','kv','ac'}
ALIAS={'inter milano':'FC Internazionale Milano','atletico madrid':'Club Atlético de Madrid','bayern munich':'FC Bayern München',
 'real betis seville':'Real Betis Balompié','juventus turin':'Juventus FC','lazio rome':'SS Lazio','bodoe/glimt':'FK Bodø/Glimt',
 'psv eindhoven':'PSV','sporting cp':'Sporting Clube de Portugal','1. fc cologne':'1. FC Köln','borussia monchengladbach':'Borussia Mönchengladbach',
 'fsv mainz':'1. FSV Mainz 05','real sociedad san sebastian':'Real Sociedad de Fútbol','espanyol barcelona':'RCD Espanyol de Barcelona',
 'deportivo alaves':'Deportivo Alavés','rc deportivo de a coruna':'RC Deportivo La Coruña','strasbourg alsace':'RC Strasbourg Alsace',
 'fenerbahce istanbul':'Fenerbahçe','galatasaray istanbul':'Galatasaray','lask linz':'LASK','sk slovan bratislava':'ŠK Slovan Bratislava',
 'club brugge':'Club Brugge KV','sv 07 elversberg':'SV 07 Elversberg','racing santander':'Real Racing Club de Santander','malaga cf':'Málaga CF',
 'le mans fc':'Le Mans FC','estac troyes':'ESTAC Troyes','paris fc':'Paris FC','olympique lyon':'Olympique Lyonnais','stade brest 29':'Stade Brestois 29','bologna fc':'Bologna FC 1909','athletic bilbao':'Athletic Club','parma calcio':'Parma Calcio 1913',
 'basaksehir':'İstanbul Başakşehir','istanbul basaksehir':'İstanbul Başakşehir','erzurum bb':'Erzurumspor','amed sk':'Amedspor','az alkmaar':'AZ','goztepe':'Göztepe',
 'queens park rangers':'Queens Park Rangers FC','wrexham afc':'Wrexham AFC','kasimpasa':'Kasımpaşa SK','rizespor':'Çaykur Rizespor','man city':'Manchester City FC','fc twente enschede':"FC Twente '65",'fc twente':"FC Twente '65",'twente':"FC Twente '65",'man united':'Manchester United FC',
 'sporting lisbon':'Sporting Clube de Portugal','cologne':'1. FC Köln','gladbach':'Borussia Mönchengladbach','brest':'Stade Brestois 29','lyon':'Olympique Lyonnais','rennes':'Stade Rennais FC 1901','lens':'Racing Club de Lens','psg':'Paris Saint-Germain FC','inter':'FC Internazionale Milano','inter milan':'FC Internazionale Milano','bologna':'Bologna FC 1909'}
def strip(s): return re.sub(r'\s*\([A-Z]{3}\)$','',s).strip()
def norm(s):
    s=unicodedata.normalize('NFKD',strip(s)).encode('ascii','ignore').decode().lower()
    toks=[t for t in re.split(r'[^a-z0-9]+',s) if t and t not in STOP]
    return ' '.join(toks)

# ---- load history
matches=[]  # (date, lg, home, away, hg, ag)
team_lg={}
_y=dt.date.today().year-(1 if dt.date.today().month<7 else 0)
for season in [f'{y}-{str(y+1)[2:]}' for y in (_y-2,_y-1,_y)]:
    for lg in LEAGUES+['uefa.cl']:
        f=f'{ARGS.data}/{season}-{lg}.json'
        try:
            with open(f, encoding='utf-8') as history_file:
                d=json.load(history_file)
        except FileNotFoundError:
            continue                         # a season/league file may legitimately not exist
        except (OSError, json.JSONDecodeError) as exc:
            print(f"WARNING: cannot read history file {f}: {exc}", file=sys.stderr)
            continue
        if not isinstance(d,dict) or not isinstance(d.get('matches'),list):
            print(f"WARNING: invalid history structure in {f}; expected a matches list", file=sys.stderr)
            continue
        for index,m in enumerate(d['matches']):
            if not isinstance(m,dict):
                print(f"WARNING: skipping malformed match {index} in {f}: expected an object", file=sys.stderr)
                continue
            s=m.get('score'); ft=s.get('ft') if isinstance(s,dict) else None
            if not ft: continue
            try:
                date=m['date']; h,a=strip(m['team1']),strip(m['team2'])
                hg,ag=ft
                if not isinstance(date,str) or not isinstance(h,str) or not isinstance(a,str) or not h or not a:
                    raise ValueError("date and team names must be non-empty strings")
                if any(isinstance(g,bool) or not isinstance(g,int) or g<0 for g in (hg,ag)):
                    raise ValueError("full-time goals must be non-negative integers")
            except (KeyError, TypeError, ValueError) as exc:
                print(f"WARNING: skipping malformed match {index} in {f}: {exc}", file=sys.stderr)
                continue
            matches.append((date,lg,h,a,hg,ag))
            if lg!='uefa.cl':
                for t in (h,a):
                    if t not in team_lg or team_lg[t][0]<=season: team_lg[t]=(season,lg)
MERGE={'ES Troyes AC':'ESTAC Troyes','Racing Santander':'Real Racing Club de Santander'}
canon={}
def C(t):
    t=MERGE.get(t,t);k=norm(t)
    return canon.setdefault(k,t)
matches=[(d,lg,C(h),C(a),x,y) for (d,lg,h,a,x,y) in matches]
tl={}
for t,v in team_lg.items():
    c=C(t)
    if c not in tl or tl[c][0]<=v[0]: tl[c]=v
team_lg=tl
known=sorted({x[2] for x in matches}|{x[3] for x in matches})
knorm={norm(k):k for k in known}
unmatched=[]
# Clubs in each league this season. A feed name may only be linked to a club in its own league: loose matching across
# leagues once sent Sporting Lisbon's result to Sporting Gijon.
cur={};_prev={}
for (d,lg,h,a,x,y) in matches:
    if lg=='uefa.cl': continue
    if d>=f'{_y}-07-01': cur.setdefault(lg,set()).update((h,a))
    elif d>=f'{_y-1}-07-01': _prev.setdefault(lg,set()).update((h,a))
for lg,v in _prev.items():
    if len(cur.get(lg,()))<10: cur.setdefault(lg,set()).update(v)      # new season not started, or its sheet is missing
euro={t for l in ('en.1','es.1','it.1','de.1','fr.1','pt.1','nl.1','tr.1','at.1') for t in cur.get(l,())}|{t for m in matches if m[1]=='uefa.cl' for t in m[2:4]}
def _alias(name):
    t=ALIAS.get(name.lower());return knorm.get(norm(t),t) if t else None
def _in(name,pool):
    """(club, score) for a feed name inside one set of clubs, or (None, 0) when unsure"""
    t=_alias(name)
    if t: return (t,1.0) if t in pool else (None,0.0)
    n=norm(name);pn={norm(c):c for c in pool}
    if n in pn: return pn[n],1.0
    c=difflib.get_close_matches(n,list(pn),n=1,cutoff=0.8)
    if c: return pn[c[0]],difflib.SequenceMatcher(None,n,c[0]).ratio()
    tn=set(n.split());sub=[q for q in pn if tn and (tn<=set(q.split()) or set(q.split())<=tn) and len(max(tn,key=len))>=3]
    return (pn[sub[0]],0.8) if len(sub)==1 else (None,0.0)
def resolve(name,lg=None):
    t=_in(name,cur[lg] if lg in cur else euro)[0] or _alias(name) or knorm.get(norm(name))
    if t: return t
    unmatched.append(name);return name      # reported by the morning task, never guessed
def resolve_pair(h,a):
    """today's games carry no league code: use the league where both clubs are found, else the European list"""
    best=(0,None)
    for lg,pool in cur.items():
        (H,s1),(A,s2)=_in(h,pool),_in(a,pool)
        if H and A and H!=A and s1+s2>best[0]: best=(s1+s2,(H,A))
    return best[1] or (resolve(h),resolve(a))
_seen={(m[0],m[2],m[3]) for m in matches}
def _dup(d,h,a):
    D=dt.date.fromisoformat(d)
    return any(((D+dt.timedelta(days=k)).isoformat(),h,a) in _seen for k in (-1,0,1))
for (d,lg,h,a,hg,ag) in R:
    H,A=resolve(h,lg),resolve(a,lg)
    if _dup(d,H,A): continue          # already in the full history (football-data)
    matches.append((d,'uefa.cl' if lg=='ucl' else lg,H,A,hg,ag));_seen.add((d,H,A))
today=[(i,t,*resolve_pair(h,a),p,h,a) for (i,t,h,a,p) in TODAY]
# Prediction and backtest modes require at least one usable historical result.
if (ARGS.predict or ARGS.backtest) and not matches:
    ap.error("no usable historical matches were loaded; check --data history files before fitting")

# ---- season standings fill the gap between our match data and today
if ARGS.standings:
    _asof=dt.date.fromisoformat(ARGS.asof) if ARGS.asof else dt.date.today()
    s0=f'{_y}-07-01';mid=(_asof-dt.timedelta(days=35)).isoformat()
    SC={'W':(2.2,0.7),'D':(1.1,1.1),'L':(0.7,2.2)}
    synth=[]
    for lg,name,W,D,L in json.load(open(ARGS.standings)):
        t=resolve(name,lg);ph='__avg_'+lg;team_lg[ph]=(f'{_y}-{str(_y+1)[2:]}',lg)
        have={'W':0,'D':0,'L':0}
        for m in matches:
            if m[1]!=lg or m[0]<s0 or t not in (m[2],m[3]):continue
            g1,g2=(m[4],m[5]) if m[2]==t else (m[5],m[4])
            have['W' if g1>g2 else 'D' if g1==g2 else 'L']+=1
        for k,c in (('W',W),('D',D),('L',L)):
            for n in range(max(0,c-have[k])):
                gf,ga=SC[k]
                synth.append((mid,lg,t,ph,gf,ga,0.75) if n%2==0 else (mid,lg,ph,t,ga,gf,0.75))
    matches+=synth
    print('synthetic gap games',len(synth))
# Name-resolution failures must be visible during ordinary prediction runs too.
if unmatched:
    print("UNMATCHED CLUB NAMES:", sorted(set(unmatched)), file=sys.stderr)
if ARGS.map:
    for (d,lg,h,a,hg,ag),(_,_,H,A,_,_) in zip(R,matches[-len(R):]): print(f'{h:32}->{H} | {a:32}->{A}')
    for x in today: print('TODAY',x[5],'->',x[2],'|',x[6],'->',x[3])

def lg_of(t): return team_lg.get(t,(None,'other'))[1]

def fit(ms, asof, half=180, ridge=3.0):
    # Historical fits must infer each club's league from this training window,
    # not from the global latest-season map built while loading all available data.
    from league_mapping import fit_league_assignments
    teams=sorted({m[2] for m in ms}|{m[3] for m in ms}|{x for tt in today for x in tt[2:4]})
    fit_team_lg=fit_league_assignments(ms, (x for tt in today for x in tt[2:4]), team_lg)
    def fit_lg_of(t): return fit_team_lg.get(t,'other')
    ti={t:i for i,t in enumerate(teams)}
    lgs=sorted({fit_lg_of(t) for t in teams}); li={l:i for i,l in enumerate(lgs)}
    nT,nL=len(teams),len(lgs); ref=li['en.1']
    H=np.array([ti[m[2]] for m in ms]);A=np.array([ti[m[3]] for m in ms])
    LH=np.array([li[fit_lg_of(m[2])] for m in ms]);LA=np.array([li[fit_lg_of(m[3])] for m in ms])
    hg=np.array([m[4] for m in ms],float);ag=np.array([m[5] for m in ms],float)
    age=np.array([(asof-dt.date.fromisoformat(m[0])).days for m in ms],float)
    w=np.exp(-math.log(2)*age/half)*np.array([m[6] if len(m)>6 else 1.0 for m in ms])
    def unpack(x):
        mu,hadv=x[0],x[1];a=x[2:2+nT];d=x[2+nT:2+2*nT];la=x[2+2*nT:2+2*nT+nL].copy();ld=x[2+2*nT+nL:].copy()
        return mu,hadv,a,d,la,ld
    def f(x):
        mu,hadv,a,d,la,ld=unpack(x)
        la=la-la[ref];ld=ld-ld[ref]
        eh=mu+hadv+la[LH]+a[H]-ld[LA]-d[A]; ea=mu+la[LA]+a[A]-ld[LH]-d[H]
        lh,lA=np.exp(eh),np.exp(ea)
        nll=np.sum(w*(lh-hg*eh))+np.sum(w*(lA-ag*ea))+ridge*(np.sum(a*a)+np.sum(d*d))
        gh=w*(lh-hg); ga=w*(lA-ag)
        g=np.zeros_like(x)
        g[0]=gh.sum()+ga.sum(); g[1]=gh.sum()
        ga_=np.zeros(nT);gd_=np.zeros(nT);gla=np.zeros(nL);gld=np.zeros(nL)
        np.add.at(ga_,H,gh);np.add.at(ga_,A,ga);np.add.at(gd_,A,-gh);np.add.at(gd_,H,-ga)
        np.add.at(gla,LH,gh);np.add.at(gla,LA,ga);np.add.at(gld,LA,-gh);np.add.at(gld,LH,-ga)
        gla[ref]=0;gld[ref]=0
        g[2:2+nT]=ga_+2*ridge*a; g[2+nT:2+2*nT]=gd_+2*ridge*d
        g[2+2*nT:2+2*nT+nL]=gla; g[2+2*nT+nL:]=gld
        return nll,g
    x0=np.zeros(2+2*nT+2*nL);x0[0]=math.log(1.3);x0[1]=0.2
    r=minimize(f,x0,jac=True,method='L-BFGS-B',options={'maxiter':3000})
    if not r.success or not np.all(np.isfinite(r.x)) or not np.isfinite(r.fun):
        raise RuntimeError(f"Poisson fit failed as of {asof}: {r.message}")
    mu,hadv,a,d,la,ld=unpack(r.x);la=la-la[ref];ld=ld-ld[ref]
    def lam(h,aw,home=True):
        i,j=ti[h],ti[aw];Li,Lj=li[fit_lg_of(h)],li[fit_lg_of(aw)]
        hv=hadv if home else 0
        return math.exp(mu+hv+la[Li]+a[i]-ld[Lj]-d[j]),math.exp(mu+la[Lj]+a[j]-ld[Li]-d[i])
    return lam,dict(hadv=hadv,mu=mu,leagues={l:(round(la[li[l]],3),round(ld[li[l]],3)) for l in lgs})

def probs(lh,la,N=10):
    from math import exp,factorial
    ph=[exp(-lh)*lh**k/factorial(k) for k in range(N+1)];pa=[exp(-la)*la**k/factorial(k) for k in range(N+1)]
    H=D=A=0
    for i in range(N+1):
        for j in range(N+1):
            v=ph[i]*pa[j]
            if i>j:H+=v
            elif i==j:D+=v
            else:A+=v
    t=H+D+A;return H/t,D/t,A/t

if ARGS.backtest:
    cut=dt.date(2026,1,1);end='2026-06-01'
    top=['en.1','es.1','it.1','de.1','fr.1']
    train=[m for m in matches if m[0]<cut.isoformat()]
    test=[m for m in matches if cut.isoformat()<=m[0]<end and m[1] in top]
    base=[0,0,0]
    for m in train:
        if m[1] in top: base[0 if m[4]>m[5] else 1 if m[4]==m[5] else 2]+=1
    bt=sum(base);base=[b/bt for b in base]
    # refit monthly for fairness
    ll=bl=acc=n=0;months=['2026-01-01','2026-02-01','2026-03-01','2026-04-01','2026-05-01','2026-06-01']
    for k in range(5):
        tr=[m for m in matches if m[0]<months[k]];te=[m for m in test if months[k]<=m[0]<months[k+1]]
        lam,_=fit(tr,dt.date.fromisoformat(months[k]))
        for m in te:
            p=probs(*lam(m[2],m[3]));o=0 if m[4]>m[5] else 1 if m[4]==m[5] else 2
            ll-=math.log(p[o]);bl-=math.log(base[o]);acc+=(max(range(3),key=lambda i:p[i])==o);n+=1
    print(f'test matches {n}  model accuracy {acc/n:.3f}  model logloss {ll/n:.4f}  baseline logloss {bl/n:.4f}  base rates {[round(b,3) for b in base]}')

if ARGS.predict:
    ASOF=dt.date.fromisoformat(ARGS.asof) if ARGS.asof else dt.date.today()
    lam,info=fit(matches,ASOF)
    print(json.dumps(info,indent=0)[:1500])
    out=[]
    for (i,t,h,a,p,hn,an) in today:
        lh,la=lam(h,a);P=probs(lh,la)
        print(f'{hn:22} v {an:22} xG {lh:.2f}-{la:.2f}  model {[round(x*100,1) for x in P]}  market {p}')
        cnt=lambda t:sum(1 for m in matches if (m[2]==t or m[3]==t) and m[0]>=(ASOF-dt.timedelta(days=365)).isoformat())
        nh,na=cnt(h),cnt(a)
        print('   matches in last year:',nh,na)
        out.append(dict(id=i,lh=round(lh,3),la=round(la,3),nh=nh,na=na))
    json.dump(out,open(ARGS.out,'w'))
    if ARGS.form:
        # last 5 real games per team and current-season league tables (synthetic gap games excluded)
        real=[m for m in matches if len(m)==6 and m[0]<ASOF.isoformat()]
        LGN={'en.1':'Premier League','en.2':'Championship','es.1':'La Liga','es.2':'La Liga 2','it.1':'Serie A','it.2':'Serie B','de.1':'Bundesliga','de.2':'2. Bundesliga','fr.1':'Ligue 1','fr.2':'Ligue 2','pt.1':'Primeira Liga','nl.1':'Eredivisie','tr.1':'Süper Lig','at.1':'Austrian Bundesliga','uefa.cl':'Champions League'}
        def short(t): return re.sub(r"\s+(FC|AFC|CF|SC|SK|FK|SV|BC|JK|AC|CFC)$","",re.sub(r"^(FC|AFC|SC|SV|AC|SS|SSC|US|AS|RC|CD|UD|RCD|CA|SL|VfB|VfL|TSG|1\.\s*FC)\s+","",t)).strip() or t
        def last5(t):
            g=sorted([m for m in real if t in (m[2],m[3])],key=lambda m:m[0])[-5:]
            r=[]
            for d,lg,h,a,x,y in reversed(g):
                home=h==t;gf,ga=(x,y) if home else (y,x)
                r.append([d,short(a if home else h),'H' if home else 'A',gf,ga,LGN.get(lg,lg)])
            return r
        F={};used=set()
        for (i,t,h,a,p,hn,an) in today:
            mt=sorted([m for m in real if {m[2],m[3]}=={h,a}],key=lambda m:m[0])[-5:]
            F[i]={'h':last5(h),'a':last5(a),'hl':lg_of(h),'al':lg_of(a),'hn':short(h),'an':short(a),
                  'hh':[[d,short(x),short(y),g1,g2,LGN.get(l,l)] for d,l,x,y,g1,g2 in reversed(mt)]}
            used.update(x for x in (lg_of(h),lg_of(a)) if x in LGN and x!='uefa.cl')
        s0=f'{_y}-07-01';T={}
        for lg in sorted(used):
            tb={};upd=''
            for d,l,h,a,x,y in real:
                if l!=lg or d<s0: continue
                upd=max(upd,d)
                for tm,gf,ga in ((h,x,y),(a,y,x)):
                    r=tb.setdefault(tm,[0,0,0,0,0,0,0])
                    r[0]+=1;r[4]+=gf;r[5]+=ga
                    if gf>ga: r[1]+=1;r[6]+=3
                    elif gf==ga: r[2]+=1;r[6]+=1
                    else: r[3]+=1
            rows=sorted(([short(t)]+v for t,v in tb.items()),key=lambda r:(-r[7],-(r[5]-r[6]),-r[5],r[0]))
            T[lg]={'name':LGN[lg],'upd':upd,'rows':rows}
        json.dump({'form':F,'tables':T},open(ARGS.form,'w'),ensure_ascii=False)
        print('form for',len(F),'games; tables:',', '.join(f"{v['name']} (to {v['upd']})" for v in T.values()))
