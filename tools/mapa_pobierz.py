# Pobiera wycinek Overture Maps: python3 mapa_pobierz.py roads|streets|water|places|borders|teren (potrzebne pyarrow)
import os, sys, time, pyarrow as pa, pyarrow.dataset as ds, pyarrow.fs as fs, pyarrow.compute as pc, pyarrow.parquet as pq
R='overturemaps-us-west-2/release/2026-12-16.0'
s3=fs.S3FileSystem(anonymous=True, region='us-west-2', request_timeout=60, connect_timeout=20)
W,S,E,N=13.8,48.8,24.4,55.0
box=(pc.field('bbox','xmin')<E)&(pc.field('bbox','xmax')>W)&(pc.field('bbox','ymin')<N)&(pc.field('bbox','ymax')>S)
jobs={'roads':('theme=transportation/type=segment',(pc.field('subtype')=='road')&pc.field('class').isin(['motorway','trunk','primary','secondary','tertiary']),['class','names','routes','geometry']),
 'streets':('theme=transportation/type=segment',(pc.field('subtype')=='road')&pc.field('class').isin(['residential','unclassified','living_street']),['geometry']),
 'water':('theme=base/type=water',pc.field('subtype').isin(['river','lake','reservoir','canal','ocean']),['subtype','class','names','geometry']),
 'places':('theme=divisions/type=division',(pc.field('subtype')=='locality'),['class','names','population','geometry']),
 'teren':('theme=base/type=land_cover',pc.field('subtype').isin(['forest','shrub','grass','urban','wetland','moss'])&(pc.field('cartography','min_zoom')==8),['subtype','geometry']),
 'borders':('theme=divisions/type=division_boundary',pc.field('subtype').isin(['country','region']),['subtype','geometry'])}
name=sys.argv[1]; path,flt,cols=jobs[name]; t=time.time()
d=ds.dataset(R+'/'+path, filesystem=s3, format='parquet')
tab=d.to_table(filter=box&flt, columns=cols)
pq.write_table(tab,name+'.parquet'); print(name,tab.num_rows,time.time()-t)
