# -*- coding: utf-8 -*-
"""src/area_places.json 의 장소에 좌표를 붙인다 (WGS84). 순서: OSM 추출본의 같은 이름 -> Nominatim 검색 -> 주소의 짧은 도로.
결과는 src/geo_cache.json 에 쌓는다.  python -X utf8 tools/geocode.py"""
import json, re, os, math, time, urllib.request, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda *a: os.path.join(ROOT, *a)
places = json.load(open(J('src', 'area_places.json'), encoding='utf-8'))['places']
cache = json.load(open(J('src', 'geo_cache.json'), encoding='utf-8')) if os.path.exists(J('src', 'geo_cache.json')) else {}
BOX = {'zhifu_old': (121.33, 37.48, 121.47, 37.62), 'zhifu_mall': (121.30, 37.47, 121.47, 37.62), 'laishan': (121.38, 37.36, 121.56, 37.53), 'kaifaqu': (121.02, 37.42, 121.36, 37.68),
       'penglai': (120.55, 37.55, 121.02, 37.92), 'muping_ymd': (121.48, 37.05, 121.96, 37.55), 'changdao': (120.55, 37.85, 120.95, 38.45), 'far': (119.5, 36.0, 122.0, 38.6)}
ok = lambda a, x, y: BOX[a][0] <= x <= BOX[a][2] and BOX[a][1] <= y <= BOX[a][3]
nz = lambda s: re.sub(r'[\s()（）·\-]', '', s)
base = lambda z: re.sub(r'[（(].*?[)）]', '', z).split('·')[0].strip()

idx = {}
for e in json.load(open(J('osm', 'pois.json'), encoding='utf-8'))['elements']:
    c = (e.get('lon'), e.get('lat')) if e['type'] == 'node' else (e['center']['lon'], e['center']['lat'])
    idx.setdefault(nz(e['tags']['name']), []).append(c)
roads = {}
for e in json.load(open(J('osm', 'roads.json'), encoding='utf-8'))['elements']:
    roads.setdefault(e['tags']['name'], []).append([(p['lon'], p['lat']) for p in e['geometry']])


def nomi(q):
    u = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode({'q': q, 'format': 'json', 'limit': 5, 'viewbox': '119.5,38.6,122.0,36.0', 'bounded': 1, 'accept-language': 'zh'})
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'places-list/1.0'}), timeout=25))
    except Exception:
        r = []
    time.sleep(1.1)
    return [(float(x['lon']), float(x['lat']), x.get('type', '')) for x in r]


stat = {}
for p in places:
    zh, a = p['zh'], p.get('area') or 'far'
    if zh in cache:
        continue
    b, res = base(zh), None
    for k in (nz(zh), nz(b), nz('烟台' + b), nz(b.replace('烟台', ''))):
        for c in idx.get(k, []):
            if ok(a, *c):
                res = [c[0], c[1], 'osm', False]
                break
        if res:
            break
    if not res and len(b) >= 2:
        for qy in (b, '烟台 ' + b):
            for lng, lat, t in nomi(qy):
                if ok(a, lng, lat) and t not in ('residential', 'administrative', 'bus_stop'):
                    res = [lng, lat, 'nominatim', False]
                    break
            if res:
                break
    if not res and p.get('addr'):
        m = re.search(r'([\u4e00-\u9fff]{1,6}?(?:路|大街|街|巷|大道))', re.sub(r'^.*?(区|市)', '', p['addr']))
        if m and m.group(1) in roads:
            segs = [g for g in roads[m.group(1)] if ok(a, *g[len(g) // 2])]
            pts = [q for g in segs for q in g]
            if pts:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                span = math.hypot((max(xs) - min(xs)) * 88000, (max(ys) - min(ys)) * 111000)
                if span < 1300:
                    mid = min(pts, key=lambda q: (q[0] - sum(xs) / len(xs)) ** 2 + (q[1] - sum(ys) / len(ys)) ** 2)
                    res = [mid[0], mid[1], 'road', True]
    cache[zh] = res
    stat[res[2] if res else 'none'] = stat.get(res[2] if res else 'none', 0) + 1
    json.dump(cache, open(J('src', 'geo_cache.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(stat, 'located', sum(1 for v in cache.values() if v), 'of', len(cache))
print('none:', [k for k, v in cache.items() if not v])
