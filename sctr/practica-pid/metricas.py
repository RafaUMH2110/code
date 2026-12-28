# metricas.py: Mp, tiempos de subida y establecimiento, caída y recuperación ante la carga
# Uso: python3 metricas.py datos/*.csv
import csv,sys
for fn in sys.argv[1:]:
    r=[{k:float(v) for k,v in x.items()} for x in csv.DictReader(open(fn))]
    st=[x for x in r if 0.2<=x['t']<1.5]
    mx=max(x['w'] for x in st); 
    tr=next(x['t'] for x in st if x['w']>=0.9*150)-0.2
    ts=max([x['t'] for x in st if abs(x['w']-150)>0.02*150])-0.2
    sat=sum(1 for x in st if abs(x['u'])>=11.999)*0.01
    pt=[x for x in r if 1.5<=x['t']<2.5]; dip=min(x['w'] for x in pt)
    tsp=max([x['t'] for x in pt if abs(x['w']-150)>0.01*150]+[1.5])-1.5
    d=[x for x in r if x['t']>=2.5]; mn=min(x['w'] for x in d)
    print(f"{fn}: Mp={100*(mx-150)/150:.1f}% tr={tr:.2f} ts2%={ts:.2f} tsat={sat:.2f} | caida={150-dip:.1f} trec1%={tsp:.2f} | bajada min={mn:.1f}")
