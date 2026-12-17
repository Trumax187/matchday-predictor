import sys,math,datetime as dt
sys.argv=['model.py','--data','/tmp/of']
ns={};exec(open('model.py').read(),ns)
fit=ns['fit'];allm=ns['matches'];probs=ns['probs']
top=['en.1','es.1','it.1','de.1','fr.1']
asof=dt.date(2025,12,1);test=[m for m in allm if '2025-12-01'<=m[0]<'2026-01-01' and m[1] in top]
gap=lambda m:'2025-09-25'<=m[0]<'2025-12-01'
full=[m for m in allm if m[0]<'2025-12-01']
nogap=[m for m in full if not gap(m)]
# synthetic from gap results (W/D/L counts only)
SC={'W':(2.2,0.7),'D':(1.1,1.1),'L':(0.7,2.2)};syn=[];cnt={}
for m in full:
    if not gap(m) or m[1]=='uefa.cl':continue
    for t,g1,g2 in ((m[2],m[4],m[5]),(m[3],m[5],m[4])):
        k='W' if g1>g2 else 'D' if g1==g2 else 'L';cnt[(m[1],t,k)]=cnt.get((m[1],t,k),0)+1
for (lg,t,k),c in cnt.items():
    ph='__avg_'+lg;ns['team_lg'][ph]=('2025-26',lg)
    for n in range(c):
        gf,ga=SC[k];syn.append(('2025-11-01',lg,t,ph,gf,ga,0.75) if n%2==0 else ('2025-11-01',lg,ph,t,ga,gf,0.75))
def ev(tr):
    lam,_=fit(tr,asof);ll=acc=0
    for m in test:
        p=probs(*lam(m[2],m[3]));o=0 if m[4]>m[5] else 1 if m[4]==m[5] else 2
        ll-=math.log(p[o]);acc+=max(range(3),key=lambda i:p[i])==o
    return round(ll/len(test),4),round(acc/len(test),3)
print('test',len(test))
print('full data      ',ev(full))
print('gap, no fill   ',ev(nogap))
print('gap + standings',ev(nogap+syn))
