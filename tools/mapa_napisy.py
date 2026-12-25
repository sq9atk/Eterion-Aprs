# Buduje eterion/static/mapa-napisy (numery dróg i nazwy ulic dla mapy wektorowej) z roads.parquet
# w bieżącym katalogu (mapa_pobierz.py roads). Potrzebne: pyarrow i shapely 2.
import json, math, os, collections, re, pyarrow.parquet as pq, shapely
HERE=os.path.dirname(os.path.abspath(__file__))
STATIC=os.path.join(HERE,'..','eterion','static')
with open(os.path.join(STATIC,'mapa-prosta','spis.json')) as f: SPIS=json.load(f)
W,S,DX,DY,K=(SPIS[k] for k in ('w','s','dx','dy','k'))
OUT=os.path.join(STATIC,'mapa-napisy'); os.makedirs(OUT,exist_ok=True)
CLASS={'motorway':0,'trunk':1,'primary':2,'secondary':3,'tertiary':4}
# siatka (stopnie), w której ten sam napis pojawia się raz
REF=(.04,.025); NAME=(.01,.006); FAR=(.4,.25)

def number(routes):
    for r in routes or []:
        net, ref = r.get('network') or '', (r.get('ref') or '').strip()
        # bez tras europejskich i dróg powiatowych oraz gminnych, żeby nie zaśmiecać mapy
        if not ref or len(ref) > 5 or 'e-road' in net or net in ('pl:local','pl:district','pl:county','pl:municipal'): continue
        return ref

def merc(y): return math.degrees(math.log(math.tan(math.pi/4+math.radians(y)/2)))

t=pq.read_table('roads.parquet')
# (rodzaj, napis, kratka) -> [łączna długość, najdłuższy odcinek, x, y, kąt, klasa]
found={}; far={}
def put(store, grid, kind, text, x, y, angle, length, cls):
    key=(kind,text,int(x//grid[0]),int(y//grid[1]))
    v=store.get(key)
    if v is None: store[key]=[length,length,x,y,angle,cls]
    else:
        v[0]+=length
        v[5]=min(v[5],cls)
        if length>v[1]: v[1:5]=[length,x,y,angle]

geo=shapely.from_wkb(t['geometry'].to_numpy(zero_copy_only=False))
for cls,names,routes,g in zip(t['class'].to_pylist(), t['names'].to_pylist(), t['routes'].to_pylist(), geo):
    ref=number(routes); name=(names or {}).get('primary')
    if name and (name==ref or len(name)>40 or re.match(r'^[A-Z]{0,3}\s?\d+[a-z]?$',name)): name=None
    if not ref and not name: continue
    c=shapely.get_coordinates(g)
    seg=[(math.hypot((b[0]-a[0])*.62, b[1]-a[1]), a, b) for a,b in zip(c[:-1],c[1:])]
    if not seg: continue
    total=sum(s[0] for s in seg)
    # punkt w połowie długości; kąt z dłuższego kawałka, żeby nie drgał na zakrętach
    walked=0
    for i,(d,a,b) in enumerate(seg):
        walked+=d
        if walked>=total/2: break
    x,y=(a[0]+b[0])/2,(a[1]+b[1])/2
    p,q=c[max(0,i-2)],c[min(len(c)-1,i+3)]
    angle=math.degrees(math.atan2(-(merc(q[1])-merc(p[1])), q[0]-p[0]))
    if angle>90: angle-=180
    if angle<-90: angle+=180
    k=CLASS[cls]
    if ref:
        put(found,REF,0,ref,x,y,0,total,k)
        if k<=2: put(far,FAR,0,ref,x,y,0,total,k)
    if name: put(found,NAME,1,name,x,y,int(round(angle)),total,k)

cells=collections.defaultdict(list); known=set(SPIS['komorki'])
for (kind,text,_,_),(total,_,x,y,angle,cls) in sorted(found.items()):
    if kind==1 and total<.0015: continue
    name='%d_%d'%((x-W)//DX,(y-S)//DY)
    if name in known: cells[name].append([round(x*K),round(y*K),kind,cls,text,angle])

def dump(name,data):
    with open('%s/%s.json'%(OUT,name),'w',encoding='utf-8') as f: json.dump({'n':data},f,separators=(',',':'),ensure_ascii=False)
for name in known:  # także puste, żeby strona nie dostawała 404
    dump(name, sorted(cells.get(name,[]), key=lambda r:(r[2],r[3])))
dump('ogolna',[[round(v[2]*K),round(v[3]*K),0,v[5],key[1],0] for key,v in sorted(far.items(), key=lambda i:(i[1][5],-i[1][0])) if v[0]>.03])
print(sum(len(v) for v in cells.values()))
