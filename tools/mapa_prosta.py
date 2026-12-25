# Buduje aprs_panel/static/mapa-prosta z plików roads/water/places/borders.parquet w bieżącym katalogu
# (wycinki Overture Maps zrobione przez mapa_pobierz.py). Potrzebne: pyarrow i shapely 2.
import json, math, os, collections, pyarrow.parquet as pq, shapely
from shapely import wkb
from shapely.ops import linemerge
W,S,E,N=13.8,48.8,24.4,55.0; DX,DY=1.0,0.5; K=10000
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','aprs_panel','static','mapa-prosta'); os.makedirs(OUT,exist_ok=True)
ROAD={'motorway':0,'trunk':1,'primary':2,'secondary':3,'tertiary':4}

def rows(name):
    t=pq.read_table(name+'.parquet')
    cols={c:t[c].to_pylist() for c in t.column_names if c!='geometry'}
    geo=shapely.from_wkb(t['geometry'].to_numpy(zero_copy_only=False))
    return cols,geo
def cells(g):
    x0,y0,x1,y1=g.bounds
    for i in range(int((max(x0,W)-W)//DX), int((min(x1,E-1e-9)-W)//DX)+1):
        for j in range(int((max(y0,S)-S)//DY), int((min(y1,N-1e-9)-S)//DY)+1):
            yield i,j
def clip(g,i,j):
    return shapely.clip_by_rect(g, W+i*DX-.002, S+j*DY-.002, W+(i+1)*DX+.002, S+(j+1)*DY+.002)
def parts(g, kind):
    if g.is_empty: return
    if g.geom_type==kind: yield g
    elif hasattr(g,'geoms'):
        for p in g.geoms: yield from parts(p,kind)
def pack(coords):
    out=[]; px=py=0; last=None
    for x,y in coords:
        a,b=round(x*K),round(y*K)
        if (a,b)==last: continue
        out += [a-px,b-py]; px,py=a,b; last=(a,b)
    return out
def merged(lines, tol):
    if not lines: return []
    g=shapely.union_all(shapely.multilinestrings(lines)) if False else shapely.multilinestrings(lines)
    m=linemerge(g)
    out=[]
    for p in parts(shapely.simplify(m,tol,preserve_topology=False),'LineString'):
        c=pack(p.coords)
        if len(c)>=4: out.append(c)
    return out

cell=collections.defaultdict(lambda: collections.defaultdict(list))
top=collections.defaultdict(list)

c,geo=rows('roads')
for cls,g in zip(c['class'],geo):
    k=ROAD[cls]
    if k<=2: top[k].append(g)
    for ij in cells(g):
        for p in parts(clip(g,*ij),'LineString'): cell[ij][('r',k)].append(p)
print('roads')

c,geo=rows('water')
lengths=collections.Counter()
for sub,cl,nm,g in zip(c['subtype'],c['class'],c['names'],geo):
    if sub=='river' and g.geom_type.endswith('LineString') and nm: lengths[nm['primary']]+=g.length
for sub,cl,nm,g in zip(c['subtype'],c['class'],c['names'],geo):
    if g.geom_type.endswith('LineString'):
        if cl not in ('river','canal'): continue
        ln=lengths.get(nm['primary'],0) if nm else 0
        if cl=='canal' and g.length<.01 and not nm: continue
        for q in parts(g,'LineString'):
            if ln>1.5: top['w'].append(q)
            for ij in cells(q):
                for p in parts(clip(q,*ij),'LineString'): cell[ij][('w',0)].append(p)
    elif g.geom_type.endswith('Polygon'):
        area=g.area  # deg^2, 1e-4 to ok. 0,8 km2
        if area<2e-5 and sub!='ocean': continue
        if area>3e-4 or sub=='ocean': top['a'].append(g)
        for ij in cells(g):
            for p in parts(clip(g,*ij),'Polygon'): cell[ij][('a',0)].append(p)
print('water')

def polys(gs,tol):
    out=[]
    for g in gs:
        for p in parts(shapely.simplify(g,tol),'Polygon'):
            rings=[pack(r.coords) for r in [p.exterior]+list(p.interiors)]
            rings=[r for r in rings if len(r)>=8]
            if rings: out.append(rings)
    return out

c,geo=rows('borders')
borders=[]
for sub,g in zip(c['subtype'],geo):
    for p in parts(g,'LineString'):
        borders.append((0 if sub=='country' else 1,p))
topb=[]
for lv,p in borders:
    q=pack(shapely.simplify(p,.003).coords)
    if len(q)>=4: topb.append([lv,q])
    for ij in cells(p):
        for s in parts(clip(p,*ij),'LineString'):
            q=pack(shapely.simplify(s,.0002).coords)
            if len(q)>=4: cell[ij][('b',lv)].append(q)

c,geo=rows('places')
RANK={'city':0,'town':1,'village':2}
seen=set(); topp=[]
items=sorted(zip(c['class'],c['names'],c['population'],geo), key=lambda r:-(r[2] or 0))
for cl,nm,pop,g in items:
    if cl not in RANK or not nm: continue
    x,y=g.x,g.y
    if not (W<=x<E and S<=y<N): continue
    key=(nm['primary'],round(x,1),round(y,1))
    if key in seen: continue
    seen.add(key)
    r=[round(x*K),round(y*K),RANK[cl],nm['primary']]
    cell[int((x-W)//DX),int((y-S)//DY)][('p',0)].append(r)
    if cl=='city' or (pop or 0)>40000: topp.append(r)

def dump(name,data):
    with open('%s/%s.json'%(OUT,name),'w',encoding='utf-8') as f: json.dump(data,f,separators=(',',':'),ensure_ascii=False)
dump('ogolna',{'r':[[k,l] for k in (2,1,0) for l in merged(top[k],.004)],'w':merged(top['w'],.003),'a':polys(top['a'],.002),'b':topb,'p':topp})
names=[]
for (i,j),d in cell.items():
    out={'r':[[k,l] for k in (4,3,2,1,0) for l in merged(d[('r',k)],.00012)],'w':merged(d[('w',0)],.00012),
         'a':polys(d[('a',0)],.00015),'b':[[lv,q] for lv in (0,1) for q in d[('b',lv)]],'p':d[('p',0)]}
    dump('%d_%d'%(i,j),out); names.append('%d_%d'%(i,j))
dump('spis',{'w':W,'s':S,'dx':DX,'dy':DY,'k':K,'komorki':sorted(names)})
