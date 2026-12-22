# -*- coding: utf-8 -*-
"""osm/shandong.osm.pbf (Geofabrik) 에서 연태 범위의 이름 있는 도로·시설을 뽑아 osm/roads.json, osm/pois.json 을 만든다."""
import osmium, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, W, N, E = 36.06, 119.54, 38.57, 121.94
KEYS = ('place', 'amenity', 'shop', 'tourism', 'leisure', 'natural', 'aeroway', 'historic', 'office', 'landuse', 'building', 'man_made', 'waterway')


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.roads, self.pois = [], []

    def want(self, t):
        return any(k in t for k in KEYS) or t.get('railway') in ('station', 'halt')

    def node(self, n):
        if 'name' in n.tags and S < n.location.lat < N and W < n.location.lon < E and self.want(n.tags):
            self.pois.append({'type': 'node', 'lon': n.location.lon, 'lat': n.location.lat, 'tags': dict(n.tags)})

    def way(self, w):
        if 'name' not in w.tags:
            return
        try:
            g = [(nd.lon, nd.lat) for nd in w.nodes if nd.location.valid()]
        except Exception:
            return
        if len(g) < 2:
            return
        cx, cy = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
        if not (S < cy < N and W < cx < E):
            return
        t = dict(w.tags)
        if 'highway' in t:
            self.roads.append({'type': 'way', 'tags': t, 'geometry': [{'lon': round(x, 6), 'lat': round(y, 6)} for x, y in g]})
        elif self.want(t):
            self.pois.append({'type': 'way', 'center': {'lon': cx, 'lat': cy}, 'tags': t})


h = H()
h.apply_file(os.path.join(ROOT, 'osm', 'shandong.osm.pbf'), locations=True, idx='flex_mem')
for n, d in (('roads', h.roads), ('pois', h.pois)):
    with open(os.path.join(ROOT, 'osm', n + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'elements': d}, f, ensure_ascii=False)
    print(n, len(d))
