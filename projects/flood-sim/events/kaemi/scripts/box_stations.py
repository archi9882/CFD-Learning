"""List stations of Civil IoT history station CSVs near the study box (TWD97 TM2 box + buffer).
Usage: python -I box_stations.py STATION_CSV [buffer_m]"""
import csv, math, sys
def tm2(lon, lat):
    a=6378137.0;f=1/298.257222101;e2=f*(2-f);k0=0.9999;lon0=math.radians(121)
    phi=math.radians(lat);lam=math.radians(lon)
    N=a/math.sqrt(1-e2*math.sin(phi)**2);T=math.tan(phi)**2;C=e2/(1-e2)*math.cos(phi)**2;A=(lam-lon0)*math.cos(phi)
    e4=e2*e2;e6=e4*e2
    M=a*((1-e2/4-3*e4/64-5*e6/256)*phi-(3*e2/8+3*e4/32+45*e6/1024)*math.sin(2*phi)+(15*e4/256+45*e6/1024)*math.sin(4*phi)-(35*e6/3072)*math.sin(6*phi))
    ep2=e2/(1-e2)
    x=250000+k0*N*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*ep2)*A**5/120)
    y=k0*(M+N*math.tan(phi)*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*ep2)*A**6/720))
    return x, y
buf = float(sys.argv[2]) if len(sys.argv) > 2 else 0
for r in csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')):
    r = {k.strip(): v for k, v in r.items()}
    try: x, y = tm2(float(r['Longitude']), float(r['Latitude']))
    except Exception: continue
    if 176000-buf <= x <= 180980+buf and 2502000-buf <= y <= 2506980+buf:
        inb = 176000 <= x <= 180980 and 2502000 <= y <= 2506980
        print(int(inb), r['station_id'], r['Code'], r['station_name'], r['OrgName'], r['PQ_name'], r['SIUnit'], round(x), round(y), sep=' | ')
