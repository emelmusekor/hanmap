# -*- coding: utf-8 -*-
"""osm/*.json (OpenStreetMap) 에서 연태의 지명·도로·시설 이름을 뽑아 한글 이름표 labels.json 을 만든다.
python -X utf8 tools/labels.py"""
import json, os, math, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ko import ko_name, HAN, reading
from build import wgs2gcj

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(n):
    with open(os.path.join(ROOT, 'osm', n), encoding='utf-8') as f:
        return json.load(f)['elements']


# ---- 연태시 경계 (점이 안에 있는지) ----
rings = []
try:
    for el in load('boundary.json'):
        segs = [[(p['lon'], p['lat']) for p in m['geometry']] for m in el.get('members', []) if m.get('type') == 'way' and m.get('role') in ('outer', '') and m.get('geometry')]
        # 끝점이 이어지는 선을 고리로 묶는다
        while segs:
            ring = segs.pop(0)
            grown = True
            while grown and ring[0] != ring[-1]:
                grown = False
                for i, s in enumerate(segs):
                    if s[0] == ring[-1]:
                        ring += s[1:]
                    elif s[-1] == ring[-1]:
                        ring += s[::-1][1:]
                    elif s[-1] == ring[0]:
                        ring = s[:-1] + ring
                    elif s[0] == ring[0]:
                        ring = s[::-1][:-1] + ring
                    else:
                        continue
                    segs.pop(i)
                    grown = True
                    break
            if len(ring) > 3:
                rings.append(ring)
except FileNotFoundError:
    pass
print('boundary rings', len(rings), [len(r) for r in rings][:10])


def inside(lng, lat):
    if not rings:
        return True
    c = False
    for r in rings:
        j = len(r) - 1
        for i in range(len(r)):
            xi, yi = r[i]
            xj, yj = r[j]
            if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                c = not c
            j = i
    return c


names, nidx = [], {}


def nid(s):
    if s not in nidx:
        nidx[s] = len(names)
        names.append(s)
    return nidx[s]


znames, zidx = [], {}


def zid(s):
    if s not in zidx:
        zidx[s] = len(znames)
        znames.append(s)
    return zidx[s]


def q(lng, lat):
    g = wgs2gcj(lng, lat)
    return round(g[0] * 1e5), round(g[1] * 1e5)


# ---- 점 이름표: [x, y, 이름, 최소 줌, 종류] ----
PLACE_Z = {'city': 8, 'town': 10, 'suburb': 12, 'village': 13, 'quarter': 13, 'neighbourhood': 14, 'hamlet': 14, 'island': 11, 'islet': 13, 'locality': 14, 'county': 9, 'district': 9}


def classify(t):
    """(최소 줌, 종류). 종류: p 지명, m 의료, s 학교, g 녹지·자연, w 물, t 교통, c 상업, o 기타"""
    if 'place' in t:
        return PLACE_Z.get(t['place'], 14), 'p'
    if t.get('boundary') == 'administrative':
        return (9 if t.get('admin_level') == '6' else 12), 'p'
    if t.get('aeroway') in ('aerodrome', 'terminal'):
        return 10, 't'
    if t.get('railway') in ('station', 'halt'):
        return 12, 't'
    a = t.get('amenity')
    if a in ('hospital',):
        return 14, 'm'
    if a in ('clinic', 'doctors', 'dentist'):
        return 16, 'm'
    if a == 'pharmacy':
        return 16, 'm'
    if a in ('university', 'college'):
        return 14, 's'
    if a == 'school':
        return 15, 's'
    if a == 'kindergarten':
        return 16, 's'
    if a in ('bus_station', 'ferry_terminal'):
        return 13, 't'
    if a in ('fuel', 'parking', 'charging_station'):
        return 17, 't'
    if a in ('townhall', 'police', 'courthouse', 'library', 'theatre', 'cinema', 'community_centre', 'post_office', 'fire_station', 'place_of_worship', 'marketplace'):
        return 15, 'o'
    if a:
        return 17, 'c'
    tr = t.get('tourism')
    if tr in ('attraction', 'museum', 'theme_park', 'zoo', 'viewpoint', 'aquarium', 'gallery'):
        return 14, 'g'
    if tr in ('hotel', 'guest_house', 'hostel', 'motel', 'resort'):
        return 16, 'c'
    if tr:
        return 16, 'o'
    le = t.get('leisure')
    if le in ('park', 'nature_reserve', 'garden', 'golf_course'):
        return 14, 'g'
    if le in ('stadium', 'sports_centre', 'marina', 'beach_resort'):
        return 15, 'g'
    if le:
        return 16, 'g'
    na = t.get('natural')
    if na in ('peak', 'bay', 'cape', 'beach', 'strait'):
        return 13, 'g' if na in ('peak', 'beach', 'cape') else 'w'
    if na in ('water', 'wetland'):
        return 14, 'w'
    if na:
        return 15, 'g'
    if 'waterway' in t:
        return (13 if t['waterway'] == 'river' else 15), 'w'
    sh = t.get('shop')
    if sh in ('mall', 'department_store'):
        return 14, 'c'
    if sh == 'supermarket':
        return 15, 'c'
    if sh:
        return 17, 'c'
    if 'historic' in t:
        return 15, 'g'
    lu = t.get('landuse')
    if lu in ('residential',):
        return 15, 'o'
    if lu in ('reservoir', 'basin'):
        return 14, 'w'
    if lu:
        return 15, 'o'
    if 'office' in t:
        return 17, 'o'
    if 'man_made' in t:
        return 16, 'o'
    if 'building' in t:
        b = t['building']
        return (16 if b in ('yes', 'apartments', 'residential', 'house') else 15), ('s' if b in ('school', 'university') else 'm' if b == 'hospital' else 'c' if b in ('commercial', 'retail', 'hotel', 'office') else 'o')
    return 17, 'o'


pts, seen, pharm = [], set(), []
for el in load('pois.json'):
    t = el.get('tags', {})
    zh = t.get('name:zh') or t.get('name') or ''
    lng, lat = (el.get('lon'), el.get('lat')) if el['type'] == 'node' else ((el.get('center') or {}).get('lon'), (el.get('center') or {}).get('lat'))
    if not zh or lng is None or not inside(lng, lat):
        continue
    z, k = classify(t)
    ko = t.get('name:ko') or ko_name(zh)
    x, y = q(lng, lat)
    key = (zh, x // 60, y // 60)
    if key in seen:
        continue
    seen.add(key)
    pts.append([x, y, nid(ko), z, k, zid(zh)])
    if t.get('amenity') in ('pharmacy', 'hospital') and HAN.search(zh):
        pharm.append({'zh': zh, 'ko': ko, 'kind': 'hospital' if t['amenity'] == 'hospital' else 'pharmacy', 'lnglat': [round(x / 1e5, 5), round(y / 1e5, 5)], 'coordsys': 'gcj02',
                      'addr': t.get('addr:full') or ((t.get('addr:street') or '') + (t.get('addr:housenumber') or '')), 'phone': t.get('phone') or t.get('contact:phone') or '', 'hours': t.get('opening_hours') or ''})

# ---- 도로 이름표: [x, y, 이름, 최소 줌, 각도] ----
ROAD_Z = {'motorway': 10, 'trunk': 11, 'primary': 12, 'secondary': 13, 'tertiary': 14, 'unclassified': 15, 'residential': 15, 'living_street': 16, 'pedestrian': 15,
          'motorway_link': 15, 'trunk_link': 15, 'primary_link': 16, 'secondary_link': 16, 'tertiary_link': 16, 'service': 16}


def merc(lng, lat):
    return lng * 111320 * math.cos(math.radians(37.5)), lat * 110540


roads = []
for el in load('roads.json'):
    t, g = el.get('tags', {}), el.get('geometry') or []
    zh = t.get('name:zh') or t.get('name') or ''
    hw = t.get('highway')
    if not zh or len(g) < 2 or hw in ('bus_stop', 'platform', 'steps', 'construction', 'proposed'):
        continue
    z = ROAD_Z.get(hw, 17)
    pg = [wgs2gcj(p['lon'], p['lat']) for p in g]
    mid = pg[len(pg) // 2]
    if not inside(g[len(g) // 2]['lon'], g[len(g) // 2]['lat']):
        continue
    xy = [merc(*p) for p in pg]
    seg = [math.hypot(xy[i + 1][0] - xy[i][0], xy[i + 1][1] - xy[i][1]) for i in range(len(xy) - 1)]
    total = sum(seg)
    if total < 40:
        continue
    ko = ko_name(zh) if ('高速' in zh or '大桥' in zh or '隧道' in zh) else ko_name(zh, keep_generic=True)
    n = max(1, min(6, int(total // 900)))
    for k in range(n):
        target, acc = total * (k + 0.5) / n, 0
        for i, d in enumerate(seg):
            if acc + d >= target and d > 0:
                f = (target - acc) / d
                lng, lat = pg[i][0] + (pg[i + 1][0] - pg[i][0]) * f, pg[i][1] + (pg[i + 1][1] - pg[i][1]) * f
                # 주변 60m 의 방향으로 각도를 잡는다
                a, b = max(0, i - 1), min(len(xy) - 1, i + 2)
                ang = math.degrees(math.atan2(xy[b][1] - xy[a][1], xy[b][0] - xy[a][0]))
                if ang > 90:
                    ang -= 180
                if ang <= -90:
                    ang += 180
                roads.append([round(lng * 1e5), round(lat * 1e5), nid(ko), z, round(-ang), min(999, round(total / 10))])
                break
            acc += d

pts.sort(key=lambda p: p[3])
roads.sort(key=lambda p: (p[3], -p[5]))
out = {'names': names, 'zh': znames, 'rd': [reading(z) for z in znames], 'pts': pts, 'roads': roads}
with open(os.path.join(ROOT, 'labels.json'), 'w', encoding='utf-8', newline='\n') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
with open(os.path.join(ROOT, 'src', 'osm_pharm.json'), 'w', encoding='utf-8', newline='\n') as f:
    json.dump(pharm, f, ensure_ascii=False, indent=0)
print('names', len(names), 'pts', len(pts), 'roads', len(roads), 'pharm/hospital', len(pharm), 'bytes', os.path.getsize(os.path.join(ROOT, 'labels.json')))
print(Counter(p[3] for p in pts), Counter(p[3] for p in roads))
