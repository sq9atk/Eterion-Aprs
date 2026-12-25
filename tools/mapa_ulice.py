# Buduje eterion/static/mapa-ulice (małe ulice dla mapy wektorowej, z bliska) z streets.parquet w bieżącym
# katalogu (mapa_pobierz.py streets). Potrzebne: pyarrow i shapely 2.
# Komórki są małe, bo strona czyta naraz tylko te, które widać. Współrzędne: przyrosty w 1/10000 stopnia.
import json, os, collections, pyarrow.parquet as pq, shapely
W,S,DX,DY,K=13.8,48.8,.25,.125,10000
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','eterion','static','mapa-ulice'); os.makedirs(OUT,exist_ok=True)

cells=collections.defaultdict(list)
for batch in pq.ParquetFile('streets.parquet').iter_batches(65536, columns=['geometry']):
    geo=shapely.from_wkb(batch['geometry'].to_numpy(zero_copy_only=False))
    for g in shapely.simplify(geo,.00008,preserve_topology=False):
        c=shapely.get_coordinates(g)
        if len(c)<2: continue
        mid=(c[0]+c[-1])/2
        out=[]; px=py=0; last=None
        for x,y in c:
            a,b=round(x*K),round(y*K)
            if (a,b)==last: continue
            out+=[a-px,b-py]; px,py=a,b; last=(a,b)
        if len(out)>=4: cells[(int((mid[0]-W)//DX), int((mid[1]-S)//DY))].append(out)

names=[]
for (i,j),lines in sorted(cells.items()):
    if i<0 or j<0: continue
    names.append('%d_%d'%(i,j))
    with open('%s/%d_%d.json'%(OUT,i,j),'w') as f: json.dump({'u':sorted(lines)},f,separators=(',',':'))
with open(OUT+'/spis.json','w') as f: json.dump({'w':W,'s':S,'dx':DX,'dy':DY,'k':K,'komorki':names},f,separators=(',',':'))
print(len(names), sum(len(v) for v in cells.values()))
