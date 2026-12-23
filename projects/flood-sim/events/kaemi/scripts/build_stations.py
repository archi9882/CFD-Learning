"""Build stations.csv from STA Locations JSON (in-box). TWD97 TM2 (lon0=121, k0=0.9999, FE=250000) via GRS80 TM series."""
import json, math, csv, sys
a=6378137.0; f=1/298.257222101; k0=0.9999; lon0=math.radians(121); FE=250000.0
e2=f*(2-f); ep2=e2/(1-e2)
def tm(lon,lat):
    p=math.radians(lat); l=math.radians(lon)-lon0
    N=a/math.sqrt(1-e2*math.sin(p)**2); T=math.tan(p)**2; C=ep2*math.cos(p)**2; A=l*math.cos(p)
    M=a*((1-e2/4-3*e2**2/64-5*e2**3/256)*p-(3*e2/8+3*e2**2/32+45*e2**3/1024)*math.sin(2*p)
         +(15*e2**2/256+45*e2**3/1024)*math.sin(4*p)-(35*e2**3/3072)*math.sin(6*p))
    x=FE+k0*N*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*ep2)*A**5/120)
    y=k0*(M+N*math.tan(p)*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*ep2)*A**6/720))
    return x,y
src,out=sys.argv[1],sys.argv[2]
d=json.load(open(src)); rows=[]
for L in d['value']:
    lon,lat=L['location']['coordinates'][:2]; x,y=tm(lon,lat)
    for T in L['Things']:
        p=T['properties']
        for D in T['Datastreams']:
            if D['name'] in ('視訊監測影格照片',): continue
            unit=D.get('unitOfMeasurement',{}).get('symbol')
            kind={'淹水深度':'flood_depth_above_ground','地下水位':'groundwater_level'}.get(D['name'],D['name'])
            rows.append(dict(station_id=p.get('stationCode'),name=f"{p.get('stationName')} [{kind}, {unit}, STA Datastream {D['@iot.id']}]",
                lon=lon,lat=lat,twd97_x=round(x,1),twd97_y=round(y,1),
                datum='depth above local ground (no vertical datum)' if kind.startswith('flood') else 'unknown (groundwater level; datum not given in STA metadata)',
                source=f"sta.colife.org.tw STA_WaterResource_v2 ({p.get('authority')})",has_2024_07_data='no (STA keeps ~1 day)'))
rows.sort(key=lambda r:r['station_id'])
with open(out,'w',newline='',encoding='utf-8') as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
inbox=sum(176000<=r['twd97_x']<=180980 and 2502000<=r['twd97_y']<=2506980 for r in rows)
print('rows',len(rows),'inside TM2 box',inbox)
print('check corner 120.265,22.617 ->',[round(v) for v in tm(120.265,22.617)])
import collections; print(collections.Counter(r['name'].split('[')[1].split(',')[0] for r in rows))
