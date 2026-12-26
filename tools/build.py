# -*- coding: utf-8 -*-
"""src/*.json 을 합쳐 data.js 를 만든다.  python -X utf8 tools/build.py
좌표는 모두 GCJ-02(고덕지도 좌표)로 맞춘다."""
import json, re, os, math, hashlib
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')


def load(name, default):
    p = os.path.join(SRC, name)
    if not os.path.exists(p):
        return default
    with open(p, encoding='utf-8') as f:
        return json.load(f)


# ---- 좌표 변환 ----
A, EE = 6378245.0, 0.00669342162296594323


def _tlat(x, y):
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tlng(x, y):
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def wgs2gcj(lng, lat):
    dlat, dlng = _tlat(lng - 105.0, lat - 35.0), _tlng(lng - 105.0, lat - 35.0)
    rad = lat / 180.0 * math.pi
    magic = 1 - EE * math.sin(rad) ** 2
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1 - EE)) / (magic * sq) * math.pi)
    dlng = (dlng * 180.0) / (A / sq * math.cos(rad) * math.pi)
    return lng + dlng, lat + dlat


def bd2gcj(lng, lat):
    x, y = lng - 0.0065, lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * math.pi * 3000.0 / 180.0)
    t = math.atan2(y, x) - 0.000003 * math.cos(x * math.pi * 3000.0 / 180.0)
    return z * math.cos(t), z * math.sin(t)


def to_gcj(ll, sys_):
    if not ll or len(ll) != 2:
        return None
    try:
        lng, lat = float(ll[0]), float(ll[1])
    except (TypeError, ValueError):
        return None
    if lat > 100 > lng:  # 순서가 뒤바뀐 것
        lng, lat = lat, lng
    s = (sys_ or 'gcj02').lower()
    if s.startswith('wgs'):
        lng, lat = wgs2gcj(lng, lat)
    elif s.startswith('bd'):
        lng, lat = bd2gcj(lng, lat)
    if not (119.5 < lng < 122.0 and 36.0 < lat < 38.6):
        return None
    return [round(lng, 5), round(lat, 5)]


HAN_RE = re.compile(r'[\u4e00-\u9fff]')
HANGUL = re.compile(r'[\uac00-\ud7a3]')


def clean_zh(zh):
    """한글만 든 괄호(지점명을 한글로만 적은 것)는 떼어 낸다."""
    zh = re.sub(r'\s*[（(]([^（()）]*)[)）]', lambda m: '' if HANGUL.search(m.group(1)) else ' (' + m.group(1).strip() + ')', zh or '')
    return re.sub(r'\s+', ' ', zh).strip()


def norm(zh):
    return re.sub(r'[\s()（）·\-]', '', zh or '').lower()


PAGE_AREA = {'펑라이': 'penglai', '옌타이산': 'zhifu_old', '차오양제': 'zhifu_old', '쒀청리': 'zhifu_old',
             '훙커우1920': 'zhifu_old', '빈하이광장': 'zhifu_old', '완다': 'zhifu_mall', '다웨청': 'zhifu_mall', '스마오': 'zhifu_old'}
KEY_AREA = {'zhangyu': 'zhifu_old', 'zfw': 'zhifu_old', 'museum': 'zhifu_mall'}


def area_by_ll(ll):
    lng, lat = ll
    if lng < 120.72 and lat > 37.88 or (lat > 37.88):
        return 'changdao'
    if lng < 121.0:
        return 'penglai' if lat > 37.7 else 'far'
    if lat < 37.3 or lng > 121.75:
        return 'far'
    if lng < 121.32:
        return 'kaifaqu'
    if lng > 121.55:
        return 'muping_ymd'
    if lng > 121.43 and lat < 37.50:
        return 'laishan'
    return 'zhifu_old' if (lat >= 37.538 and lng >= 121.393) else 'zhifu_mall'


plan = load('plan_places.json', {'places': [], 'mapPins': {'pins': {}}})
PINS = plan.get('mapPins', {}).get('pins', {})


def pin(key):
    v = PINS.get(key)
    return list(v['lnglat']) if v else None


# 일정 페이지에 좌표가 없던 곳: OSM에서 찾은 좌표(WGS84) 또는 가까운 기준점
EXTRA_LL = {'zfw': (to_gcj([121.38747, 37.54349], 'wgs84'), False), 'museum': (to_gcj([121.38784, 37.53592], 'wgs84'), False)}
APPROX_ZH = {'万达广场': 'mo_wd', '城隍庙': 'sc_center', '所城刘氏大院': 'sc_center', '天后行宫': 'sc_center', '蓬莱水城': 'penglaige'}
EXTRA_PIN = {'dk_meetfresh': 'meetfresh_dyc', 'dk_heytea': 'heytea_zh', 'dk_mixue': 'mixue_sml', 'dk_manji': 'manji_zh', 'dk_dao': 'dao_coffee',
             'dk_sugar': 'sugar_coffee', 'dk_pagoda': 'pagoda_wd', 'ht_baina': 'baina_hotel', 'sh_shimao': 'jjy_sm', 'dk_sbx': 'chaoyangjie'}
EXTRA_APPROX = {'sh_shimao', 'dk_sbx', 'dk_dao', 'dk_sugar'}

out, seen = [], {}


def add(p):
    k = norm(p['zh'])
    if not k:
        return
    if k not in seen and '·' in p['zh']:
        # 긴 이름의 첫 마디(+지점명)가 이미 있는 곳이면 같은 곳으로 본다
        first = p['zh'].split('·')[0].strip()
        m = re.search(r'\(([^()]*)\)\s*$', p['zh'])
        for alt in ([norm(first + m.group(1))] if m else []) + [norm(first)]:
            if alt in seen and (alt != norm(first) or '(' not in seen[alt]['zh']):
                k = alt
                break
    if k in seen:
        o = seen[k]
        for f in ('rating', 'ratingSrc', 'addr', 'phone', 'hours', 'll'):
            if not o.get(f) and p.get(f):
                o[f] = p[f]
                if f == 'll':
                    o['approx'] = p.get('approx')
        return
    if not p.get('id') or p['id'].startswith('ox'):
        p['id'] = ('x' if p.get('cat') == 'pharm' else 'a') + hashlib.md5(k.encode('utf-8')).hexdigest()[:7]  # 다시 만들어도 바뀌지 않는 번호
    seen[k] = p
    out.append(p)


# 1) 내 연태 일정에 나온 곳
for p in plan['places']:
    zh = clean_zh(p.get('zh'))
    if not zh or zh == '北河街':
        continue
    note = re.sub(r'\s*·?\s*좌표: [^·.]*', '', p.get('note') or '')
    note = re.sub(r'페이지[^.]*좌표[^.]*\.?', '', note)
    note = re.sub(r'(DRK|mapPins|페이지 내부)[^.]*\.?', '', note)
    note = re.sub(r"지점명 '[^']*'은 한글로만 적혀 있어요\.?", '', note).strip(' ·')
    days = p.get('day') or []
    ll, approx = to_gcj(p.get('lnglat'), 'gcj02'), (p.get('coordAcc') or 0) >= 1
    if not ll and p.get('key') in EXTRA_LL:
        ll, approx = EXTRA_LL[p['key']]
    if not ll and zh in APPROX_ZH:
        ll, approx = pin(APPROX_ZH[zh]), True
    add({'id': 'pl_' + (p.get('key') or norm(zh)[:8]), 'ko': p['ko'], 'zh': zh, 'addr': '' if HANGUL.search(p.get('addr') or '') else (p.get('addr') or ''),
         'area': KEY_AREA.get(p.get('key')) or PAGE_AREA.get(p.get('area')) or (area_by_ll(ll) if ll else 'zhifu_old'),
         'cat': p['cat'], 'desc': p.get('desc') or '', 'note': note, 'plan': True, 'll': ll, 'approx': approx,
         'day': '·'.join(str(d) for d in days) if days else '',
         'menu': [{'zh': m.get('zh', ''), 'ko': m.get('ko', ''), 'price': m.get('price', '') or ''} for m in (p.get('menu') or [])]})

# 2) 일정의 마실 것·과일·쇼핑, 숙소
for p in load('plan_extra.json', []):
    key = EXTRA_PIN.get(p['id']) or p['id'].split('_', 1)[1]
    p['plan'], p['ll'], p['approx'] = True, pin(key), p['id'] in EXTRA_APPROX
    add(p)

# 2-1) 역·터미널
for p in load('transit.json', []):
    ll = to_gcj(p['lnglat'], 'wgs84')
    add({'id': p['id'], 'ko': p['ko'], 'zh': p['zh'], 'area': area_by_ll(ll), 'cat': 'transit', 'desc': p['desc'], 'll': ll, 'approx': bool(p.get('approx')), 'trip': p.get('trip') or ''})

# 2-1b) 쿵퉁다오: 부두와 섬 안의 곳들(좌표는 GCJ-02, 섬 안 위치는 위성사진에서 잡은 값). isle=배로 들어가는 곳
for p in load('kongtong.json', []):
    ll = to_gcj(p['lnglat'], 'gcj02')
    add({**{k: v for k, v in p.items() if k != 'lnglat'}, 'area': 'isle' if p.get('isle') else p.get('area') or area_by_ll(ll), 'll': ll, 'approx': bool(p.get('approx')), 'menu': [{'zh': z, 'ko': k, 'price': ''} for z, k in p.get('menu', [])]})

# 2-2) 공항 안 식당: 국제선 승객이 갈 수 있는 곳만 (보안검색 전, 국제선 출국심사 후)
AIR = []
for i, p in enumerate(x for x in load('airport_food.json', {}).get('places', []) if x.get('zone') in ('landside', 'intl_airside')):
    zh = re.sub(r'[（(]安检外[）)]', '', p['zh'])
    q = {'id': 'ap_%d' % i, 'ko': '공항 ' + p['ko'], 'zh': zh, 'kw': p.get('zh_query') or zh, 'area': 'penglai', 'cat': p['cat'], 'desc': p.get('desc') or '',
         'note': '위치: %s · 영업 %s (공항 사이트에 적힌 시간이고 날짜가 없어요)' % (p['where'], p['hours']), 'll': [120.98547, 37.65169], 'approx': True}
    seen['__ap%d' % i] = q
    out.append(q)
    AIR.append(q['id'])

# 3) 지역별 조사
# 일정에 이미 있는 곳과 이름만 다른 것은 일정 쪽에 별점만 옮긴다
SAME = {'烟台山景区': '烟台山', '烟台滨海广场': '滨海广场', '虹口1920历史文化街区': '虹口1920', '八仙过海景区': '八仙过海', '芝罘万达广场': '万达广场', '世茂广场': '烟台世茂广场',
        '蓬莱春(芝罘店)': '蓬莱春', '百纳·观澜(朝阳街店)': '百纳·观澜', '旺角小渔村(二马路店)': '旺角小渔村', 'Burno Coffee Pro 部落鸟咖啡(大悦城店)': '部落鸟咖啡 Burno Coffee Pro (大悦城店)', '友利砂锅居': '友利砂锅居'}
SAME = {norm(k): norm(v) for k, v in SAME.items()}
GEO = load('geo_cache.json', {})
for p in load('area_places.json', {'places': []})['places']:
    zh = clean_zh(p.get('zh'))
    ll, approx = to_gcj(p.get('lnglat'), p.get('coordsys')), bool(p.get('coordApprox'))
    g = GEO.get(p.get('zh'))
    if not ll and g:
        ll, approx = to_gcj(g[:2], 'wgs84'), bool(g[3])
    kw = ''
    if zh.count('·') >= 2:  # 여행 사이트식 긴 이름은 첫 마디와 지점명만 검색어로 쓴다
        m = re.search(r'\(([^()]*)\)\s*$', zh)
        kw = zh.split('·')[0].strip() + (' ' + m.group(1) if m else '')
    if norm(zh) in SAME and SAME[norm(zh)] in seen:
        o = seen[SAME[norm(zh)]]
        if p.get('rating') and not o.get('rating'):
            o['rating'], o['ratingSrc'] = p['rating'], (p.get('ratingSrc') or '').replace('携程', '씨트립')
        continue
    if not ll and not p.get('rating'):
        continue  # 지도에 찍을 수 없고 평점도 없는 곳은 뺀다
    add({'kw': kw, 'ko': p['ko'], 'zh': zh, 'addr': p.get('addr') or '', 'area': p.get('area') or (area_by_ll(ll) if ll else ''), 'cat': p.get('cat') or 'other',
         'desc': p.get('desc') or '', 'note': '' if p.get('conf') == '2+' else '소개한 곳이 하나뿐이에요. 가기 전에 영업을 확인해요.',
         'rating': p.get('rating'), 'ratingSrc': re.sub(r'\((\d+) reviews?\)', r'(후기 \1건)', (p.get('ratingSrc') or '').replace('携程', '씨트립')), 'll': ll, 'approx': approx})

# 3-1) 테마별 맛집: 새로 넣는 가게(좌표는 GCJ-02)와 이미 있는 가게의 고친 내용
TH = load('themes.json', {'places': [], 'patch': {}, 'themes': []})
th_menu = lambda a: [{'zh': m[0], 'ko': m[1], 'price': m[2] if len(m) > 2 else ''} for m in a]
for p in TH['places']:
    ll = to_gcj(p.get('lnglat'), 'gcj02')
    add({**{k: v for k, v in p.items() if k != 'lnglat'}, 'cat': p.get('cat', 'food'), 'area': area_by_ll(ll) if ll else p['area'], 'll': ll, 'approx': True, 'menu': th_menu(p.get('menu', []))})
for zh, v in TH['patch'].items():
    seen[norm(zh)].update({**v, **({'menu': th_menu(v['menu'])} if 'menu' in v else {})})

# 4) 약국·병원
# 좌표(WGS84): 병원은 OSM에서 찾은 값, 약국은 주소의 거리·번지로 잡은 대략 위치
HOSP, SWH, JFS, NDJ, BML = (121.38432, 37.53442), (121.38672, 37.53841), (121.40010, 37.53186), (121.38784, 37.53592), (121.3952, 37.5430)
PH_LL = {norm(k): v for k, v in {
    '烟台毓璜顶医院': (*HOSP, False), '烟台山医院': (121.40008, 37.54222, True), '烟台毓璜顶医院莱山院区': (121.41421, 37.45540, False),
    '漱玉平民大药房(毓璜顶店)': (*HOSP, True), '燕喜堂(庆善街店)': (*HOSP, True), '中医世家(毓璜顶店)': (*HOSP, True), '立健药店(北大街店)': (*HOSP, True),
    '烟台国药大药房': (*SWH, True), '漱玉平民大药房(解放路店)': (*JFS, True), '燕喜堂(解放路店)': (*JFS, True), '立健药店(百药堂店)': (121.40008, 37.54222, True),
    '烟台润药大药房': (*NDJ, True), '中医世家(南大街中心店)': (*NDJ, True), '立健药店(北马路店)': (*BML, True), '燕喜堂(北马路93号)': (*BML, True),
    '立健药店(莱山万象城一店)': (121.43311, 37.47432, True), '立健药店(开发区泰山路7号)': (121.26290, 37.55328, True)}.items()}
ph = load('pharmacy.json', {})
for i, p in enumerate(ph.get('places', [])):
    zh = clean_zh(p.get('zh'))
    ll, approx = to_gcj(p.get('lnglat'), p.get('coordsys')), bool(p.get('coordApprox'))
    if not ll and norm(zh) in PH_LL:
        lng, lat, approx = PH_LL[norm(zh)]
        ll = to_gcj([lng, lat], 'wgs84')
    txt = zh + (p.get('addr') or '')
    p['area'] = p.get('area') or ('laishan' if '莱山' in txt else 'kaifaqu' if '开发区' in txt else None)
    add({'id': 'rx%02d' % (i + 1), 'ko': p['ko'], 'zh': zh, 'addr': p.get('addr') or '', 'phone': p.get('phone') or '', 'hours': p.get('hours') or '',
         'area': p.get('area') or (area_by_ll(ll) if ll else 'zhifu_mall'), 'cat': 'pharm', 'desc': p.get('desc') or '',
         'level': p.get('level') or 'ask', 'kind': p.get('kind') or 'pharmacy', 'll': ll, 'approx': approx})

# 5) 지도 자료(OpenStreetMap)에 올라 있는 약국·병원 전부
for i, p in enumerate(load('osm_pharm.json', [])):
    ll = to_gcj(p.get('lnglat'), 'gcj02')
    if not ll:
        continue
    hosp = p['kind'] == 'hospital'
    # 시내(즈푸·라이산·개발구)의 약국과 종합병원만 남긴다
    if area_by_ll(ll) not in ('zhifu_old', 'zhifu_mall', 'laishan', 'kaifaqu') or not HAN_RE.search(p['zh']) or len(p['zh']) < 4:
        continue
    if re.search(r'卫生室|卫生院|卫生服务|诊所|门诊|口腔|眼科|妇产|妇幼|整骨|骨科|肺科|精神|疗养|预防|防治|疾病|美容|宠物|兽', p['zh']):
        continue
    add({'id': 'ox%03d' % (i + 1), 'ko': p['ko'], 'zh': clean_zh(p['zh']), 'addr': p.get('addr') or '', 'phone': p.get('phone') or '', 'hours': p.get('hours') or '',
         'area': area_by_ll(ll), 'cat': 'pharm', 'kind': p['kind'], 'level': 'ask', 'll': ll,
         'desc': '지도 자료에 올라 있는 병원이에요. 처방을 받으려면 내분비과(内分泌科)를 찾아요.' if hosp else '지도 자료에 올라 있는 약국이에요. 穆峰达가 있는지는 가서 물어봐야 해요.'})

# 같은 자리에 겹친 핀은 조금씩 벌린다 (약 25m 간격의 원)
groups = {}
for p in out:
    if p.get('ll'):
        groups.setdefault((round(p['ll'][0], 4), round(p['ll'][1], 4)), []).append(p)
for g in groups.values():
    if len(g) > 1:
        for i, p in enumerate(g):
            a = 2 * math.pi * i / len(g)
            r = 0.00022 * (1 + len(g) / 8)
            p['ll'] = [round(p['ll'][0] + r * math.cos(a) * 1.26, 5), round(p['ll'][1] + r * math.sin(a), 5)]
            p['approx'] = True

# 한자 옆에 적을 한글 소리
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ko import reading
for p in out:
    p['rd'] = reading(p['zh'])
    for m in p.get('menu') or []:
        m['rd'] = reading(m['zh'])
for x in ph.get('phrases', []):
    x['rd'] = reading(x['zh'])

for p in out:
    if p['zh'] in ('烟台蓬莱国际机场', '蓬长客港'):
        p['cat'] = 'transit'
ORDER = {'confirmed': 0, 'likely': 1, 'ask': 2}
out.sort(key=lambda p: (0 if p.get('plan') else 1, ORDER.get(p.get('level'), 0), -(p.get('rating') or 0)))
for p in out:
    for k in [k for k, v in p.items() if v in ('', None, [], False)]:
        del p[k]

# 숙소·입장권·섬 조사
HI = load('hotels_islands.json', {})
HLL = {'张裕解百纳1892酒店(烟台山景区朝阳步行街店)': ([121.4005, 37.5467], 'gcj02'), '烟台金海湾酒店': ([121.39805, 37.54638], 'wgs84'), '烟台滨海广场城际酒店': ([121.4035, 37.5395], 'gcj02'),
       '烟台世茂希尔顿酒店': ([121.4062, 37.5398], 'gcj02'), '烟台滨海广场所城里大街亚朵见野酒店': ([121.4010, 37.5352], 'gcj02'), '烟台朵悦酒店(烟台站滨海广场店)': ([121.4025, 37.5350], 'gcj02'),
       '烟台芝罘福朋喜来登酒店': ([121.3835, 37.5400], 'gcj02'), '烟台站万达广场漫亭酒店': ([121.3915, 37.5348], 'gcj02'), '烟台站南大街亚朵酒店': ([121.3870, 37.5343], 'gcj02'),
       '烟台莱山渔人码头海景亚朵见野酒店': ([121.44789, 37.51799], 'wgs84'), '烟台黄海宾馆(第二海水浴场渔人码头店)': ([121.4500, 37.5230], 'gcj02'), '烟台金沙滩喜来登度假酒店': ([121.2300, 37.5790], 'gcj02'),
       '烟台金海岸希尔顿酒店': ([121.17985, 37.58182], 'wgs84'), '蓬莱饭店(蓬莱阁景区蓬长客港店)': ([120.7710, 37.8220], 'gcj02'), '蓬莱万享嘉轩酒店(蓬莱阁第一海水浴场店)': ([120.7650, 37.8220], 'gcj02'),
       '烟台机场国际酒店': ([120.9900, 37.6550], 'gcj02')}
def hrate(h):
    m = re.search(r'후기 ([\d,]+)건', h.get('ratingSrc') or '')
    return str(h['rating']), '트립닷컴 10점 만점' + (' (후기 %s건)' % m.group(1) if m else '')
# 숙박료는 hotel_prices.json(2027-01-12~15, 3박, 2명, 침대 2개 방, 무료 취소) 하나만 따른다
HP = load('hotel_prices.json', {'hotels': {}})
def won(n):
    return f'{n:,}원'
def hprows(d):
    day = f"2026년 12월 {int(d['when'][-2:])}일 · 트립닷컴"
    if not d.get('total'):
        return [['트윈룸', '1월 12~15일에는 트윈룸이 없어요. 침대 하나짜리 방만 나와요.'], ['확인한 날', day]]
    yuan = round(d['total'] / HP['nights'] / 200)
    bf = {0: '조식 없음', 1: '조식 1인 포함'}.get(d['bf'], '조식 2인 포함')
    rows = [['3박 합계', f"{won(d['total'])} · {bf} · 세금 포함"], ['1박', f"{won(round(d['total'] / HP['nights']))} (약 {yuan}위안)"], ['방', f"{d['room']} · {d['bed']} · {d['size']}"]]
    if d.get('btotal') and d['bf'] < 2:
        rows.append(['조식 2인 포함', f"3박 {won(d['btotal'])} (1박 약 {round(d['btotal'] / HP['nights'] / 200)}위안)" + (f" · {d['broom']}" if d['broom'] != d['room'] else '')])
    x = d.get('mix')
    if x:  # 침대 하나가 더 큰 방
        b2 = f" · 2인 조식 포함 {won(x['btotal'])}" if x['btotal'] and x['bf'] < 2 else ''
        rows.append(['한쪽 침대가 큰 방', f"{x['beds']} · {x['room']} · {x['size']} · 3박 {won(x['total'])} · " + {0: '조식 없음', 1: '조식 1인 포함'}.get(x['bf'], '조식 2인 포함') + b2])
    m = re.search(r'(\d+)월 (\d+)일 ([\d:]+)', d['cancel'])
    rows.append(['취소', f'{m[1]}월 {m[2]}일 {m[3]} 전까지 무료' if m else '취소하면 돌려받지 못해요'])
    rows.append(['확인한 날', day + ' · 예약할 때 값이 달라질 수 있어요'])
    return rows
byn = {norm(p['zh']): p for p in out}
for h in HI.get('existing', []):
    o = byn.get(norm(h['zh']))
    if o and h.get('rating'):
        o['rating'], o['ratingSrc'] = hrate(h)
        o['turl'] = h.get('tripUrl') or ''
        pass
for h in HI.get('hotels', []):
    ll, cs = HLL[h['zh']]
    ll = to_gcj(ll, cs)
    r, rs = hrate(h)
    out.append({'id': 'ht' + hashlib.md5(norm(h['zh']).encode('utf-8')).hexdigest()[:7], 'ko': h['ko'], 'zh': h['zh'], 'area': area_by_ll(ll), 'cat': 'hotel', 'desc': h['why'],
                'note': re.sub(r' ?(참고 가격이 다른 호텔보다 높아요\. )?두 가격 표시의 차이가 커서 날짜를 넣고 다시 확인해야 해요\.', '', h.get('caution') or '').strip(), 'addr': h['addr'], 'rating': r, 'ratingSrc': rs, 'turl': h.get('tripUrl') or '', 'll': ll, 'approx': cs == 'gcj02'})
HPI = {norm(z): d for z, d in HP['hotels'].items()}
for p in out:
    if p['cat'] == 'hotel':
        d = HPI.get(norm(p['zh']))
        if not d:
            raise SystemExit('숙박료가 없다: ' + p['zh'])
        p['hp'], p['won'] = hprows(d), d.get('total') or 0
        if d.get('ll'):  # 트립닷컴에 실린 고덕 좌표(GCJ-02)
            p['ll'] = d['ll']
            p['area'] = area_by_ll(p['ll'])
            p.pop('approx', None)
        p['turl'] = f"https://kr.trip.com/hotels/detail/?hotelId={d['id']}&checkIn={HP['checkIn']}&checkOut={HP['checkOut']}&adult=2&children=0&crn=1&curr=KRW&locale=ko-KR"
        if d.get('rating'):
            p['rating'], p['ratingSrc'] = d['rating'], f"트립닷컴 10점 만점 (후기 {d['rev']}건)"
        p.pop('plan', None)
        if p['zh'] == HP.get('pick'):  # 정한 숙소
            p['plan'], p['note'] = True, HP['pickNote'] + ' ' + (p.get('note') or '')
        if not p.get('note'):
            p.pop('note', None)
ll = to_gcj([121.3937, 37.6037], 'wgs84')
out.append({'id': 'is_zhifudao', 'ko': '즈푸다오 (즈푸도)', 'zh': '芝罘岛', 'area': 'zhifu_mall', 'cat': 'sight', 'desc': '모래톱으로 뭍과 이어진 섬이에요. 라오예산(298m), 둥커우촌(일출), 시커우촌(해넘이)이 있어요.', 'll': ll, 'approx': True})
byn = {norm(p['zh']): p for p in out}
TKZ = {'蓬莱阁': ['蓬莱阁'], '三仙山风景区': ['三仙山风景区'], '八仙过海景区': ['八仙过海'], '张裕酒文化博物馆': ['张裕酒文化博物馆'], '烟台山景区 (烟台山灯塔)': ['烟台山'],
       '蓬莱欧乐堡海洋极地世界': ['蓬莱欧乐堡海洋极地世界'], '养马岛': ['养马岛'], '长岛 (九丈崖·月牙湾 등 景区 联票, 蓬莱-长岛 船票)': ['九丈崖', '蓬长客港'], '崆峒胜境 (崆峒岛)': ['崆峒胜境']}
for t in HI.get('tickets', []):
    for z in TKZ.get(t['zh'], []):
        o = byn.get(norm(z))
        if o:
            o['tk'] = [['값', t.get('price') or ''], ['겨울 시간', t.get('hours_winter') or '확인하지 못했어요.'], ['여권으로 사기', t.get('passport') or '']]
ISZ = {'养马岛': ['养马岛'], '长岛 (南长山岛·北长山岛, 九丈崖, 月牙湾)': ['九丈崖', '蓬长客港', '长岛南北长山旅游景区'], '崆峒岛 (崆峒胜境)': ['崆峒胜境'], '芝罘岛': ['芝罘岛']}
for t in HI.get('islands', []):
    for z in ISZ.get(t['zh'], []):
        o = byn.get(norm(z))
        if o:
            o['isl'] = [['가는 법', t['how']], ['1월', t['winter']], ['걸리는 시간', t['time']], ['표', t['tickets']]]

# 샤오훙수 조사: 이미 있는 곳에는 평을 붙이고, 두 편 이상에서 추천된 새 곳은 넣는다
XSAME = {'烟台山景区': '烟台山', '烟台海昌渔人码头': '海昌渔人码头风景区', '八仙过海景区': '八仙过海', '建兴饭店蓬莱小面': '建兴面馆 (东关路店)', '灼壳Fjake': '灼壳',
         'Burno Coffee Pro 部落鸟咖啡(大悦城店)': '部落鸟咖啡 Burno Coffee Pro (大悦城店)', '虹口1920(苹果小镇)': '虹口1920', '金沙滩海滨公园(孤独的鲸)': '金沙滩海滨公园', '广仁路': '广仁路开埠文化旅游区',
         '钟书阁(烟台朝阳街店)': '钟书阁', '荣祥海鲜': '荣祥海鲜·鲁菜·音乐餐厅·东聚阁 (朝阳街店)', '旺角小渔村(二马路店)': '旺角小渔村', '百纳·观澜(朝阳街店)': '百纳·观澜', '蓬莱春(芝罘店)': '蓬莱春',
         '万达广场(烟台芝罘店)': '万达广场', '白浪咖啡(渔人码头)': '白浪咖啡 (渔人码头店)', '东升灌浆包': '东升灌浆包 (辛庄街总店)'}
XLL = {'东炮台海滨风景区': ([121.43072, 37.53423], False), '文成城堡': ([120.94776, 37.76517], False), 'ChaDu躔度咖啡(莱山灯塔店)': ([121.44752, 37.48856], False),
       '映像烟台(时光塔店)': ([121.21681, 37.57461], True), 'FUNAPPLE苹果艺术商店': ([121.40768, 37.53771], True), '李氏疙瘩汤海鲜大排档(烟台山店)': ([121.40113, 37.54582], True)}
byz = {norm(p['zh']): p for p in out}
for x in load('xhs.json', {}).get('places', []):
    if x['srcKind'] == 'other':
        continue
    o = byz.get(norm(XSAME.get(x['zh'], x['zh'])))
    if not o:
        if x['score'] < 2 or x['zh'] not in XLL:
            continue
        ll, ap = XLL[x['zh']]
        ll = to_gcj(ll, 'gcj02' if x['zh'].startswith('李氏') else 'wgs84')
        o = {'id': 'h' + hashlib.md5(norm(x['zh']).encode('utf-8')).hexdigest()[:7], 'ko': x['ko'], 'zh': x['zh'], 'area': area_by_ll(ll), 'cat': x['cat'], 'desc': '', 'addr': x.get('addr') or '', 'll': ll, 'approx': ap}
        out.append(o)
        byz[norm(o['zh'])] = o
    o['xhs'], o['xn'], o['xc'] = x['score'], x['why'], x.get('caution') or ''
byzh = {norm(p['zh']): p['id'] for p in out}
scen = []
for sc in load('scenarios.json', []):
    ids = []
    for z in sc['zh']:
        if norm(z) in byzh:
            ids.append(byzh[norm(z)])
        else:
            print('!! scenario', sc['k'], 'missing', z)
    if sc['k'] == 'depart':
        ids += AIR
    # seq: 적힌 차례대로 가는 상황(번호와 길 선이 나온다). 나머지는 골라 가는 목록이라 번호가 없다
    if sc.get('seq') and len(sc['notes']) != len(ids):
        raise SystemExit('순서 상황의 장소가 빠졌다: ' + sc['k'])
    if sc['k'] == 'stay':  # 숙소는 모두 넣고 트윈룸 값이 싼 순서로 세운다
        AR = {'zhifu_old': '구시가', 'zhifu_mall': '쒀청리·완다·역', 'kaifaqu': '개발구 바닷가', 'laishan': '라이산', 'penglai': '펑라이', 'far': '공항'}
        hs = sorted((p for p in out if p['cat'] == 'hotel'), key=lambda p: (p['zh'] != HP.get('pick'), not p['won'], p['won']))
        ids = [p['id'] for p in hs]
        scen.append({'k': sc['k'], 'e': sc['e'], 't': sc['t'], 'tips': sc['tips'], 'ids': ids, 'notes': [
            ('정한 숙소 · ' if p['zh'] == HP.get('pick') else '') + ('라이산 바닷가' if p['area'] == 'zhifu_mall' and p['ll'][0] > 121.42 else AR[p['area']]) + ' · ' + ((f"3박 {won(p['won'])} · " + p['hp'][0][1].split(' · ')[1]) if p['won'] else '트윈룸 없음') for p in hs]})
        continue
    scen.append({'k': sc['k'], 'e': sc['e'], 't': sc['t'], 'tips': sc['tips'], 'ids': ids, **({'seq': 1, 'notes': sc['notes']} if sc.get('seq') else {})})
themes, themed = [], set()
for t in TH['themes']:
    ids = list(AIR) if t['k'] == 'th_air' else []
    for z in t['zh']:
        if norm(z) not in byzh:
            raise SystemExit('테마 %s에 없는 가게: %s' % (t['k'], z))
        ids.append(byzh[norm(z)])
    ids = [i for i in ids if any(p['id'] == i and p['cat'] == 'food' for p in out)]
    themed |= set(ids)
    if t.get('notes') and len(t['notes']) != len(ids):
        raise SystemExit('테마 설명 수가 맞지 않는다: ' + t['k'])
    themes.append({'k': t['k'], 'e': t['e'], 't': t['t'], 'tips': t['tips'], 'ids': ids, **({'notes': t['notes']} if t.get('notes') else {})})
for p in out:
    if p['cat'] == 'food' and p['id'] not in themed:
        raise SystemExit('테마가 없는 맛집: ' + p['zh'])
route = []
for d in load('route.json', []):
    ids, notes = [], []
    for z, n in d['stops']:
        if norm(z) in byzh:
            ids.append(byzh[norm(z)]); notes.append(n)
        else:
            print('!! route', d['k'], 'missing', z)
    route.append({'k': d['k'], 'e': '💨' if d.get('alt') else '', 't': d['t'], 'tips': d['tips'], 'ids': ids, 'notes': notes, **({'alt': 1} if d.get('alt') else {})})
# 며칠째인지는 route.json 하나만 따른다. 옛 일정의 'N일차 …' 문장은 지운다
for p in out:
    days = [d['k'][1:] for d in route if p['id'] in d['ids'] and not d.get('alt')]
    p.pop('day', None)
    if days:
        p['day'], p['plan'] = '·'.join(days), True
    elif any(p['id'] in d['ids'] for d in route):  # 배가 쉬는 날 일정에만 있는 곳
        p['plan'], p['alt'] = True, 1
    for f in ('desc', 'note'):
        if re.search(r'\d일차', p.get(f) or '') and p['id'] not in ('ap_0',) and p['cat'] != 'transit':
            p[f] = ' '.join(x for x in re.split(r'(?<=[가-힣)]\.) ', p[f]) if not re.search(r'\d일차', x)).strip()
            if not p[f]:
                del p[f]
# 여행모드에 남길 곳: 샤오훙수에서 두 편 이상 추천된 곳과 꼭 필요한 교통·약국·공항 식당
PICK = {byzh[norm(z)] for z in ('烟台蓬莱国际机场', '烟台站', '烟台毓璜顶医院', '漱玉平民大药房 (毓璜顶店)', '燕喜堂 (庆善街店)') if norm(z) in byzh} | set(AIR[:2])
for p in out:
    if p['id'] in PICK or (p.get('xhs') or 0) >= 2:
        p['pick'] = 1
pharm = {k: ph.get(k, []) for k in ('summary_ko', 'prices', 'phrases', 'storage_ko', 'customs_ko', 'unclear_ko')}
with open(os.path.join(ROOT, 'data.js'), 'w', encoding='utf-8', newline='\n') as f:
    f.write('const PLACES = ' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n')
    f.write('const ROUTE = ' + json.dumps(route, ensure_ascii=False, separators=(',', ':')) + ';\n')
    f.write('const SCEN = ' + json.dumps(scen, ensure_ascii=False, separators=(',', ':')) + ';\n')
    f.write('const THEMES = ' + json.dumps(themes, ensure_ascii=False, separators=(',', ':')) + ';\n')
    f.write('window.PHARM = ' + json.dumps(pharm, ensure_ascii=False, separators=(',', ':')) + ';\n')

print(len(out), 'places,', sum(1 for p in out if p.get('ll')), 'with coordinates')
print(Counter(p['area'] for p in out))
print(Counter(p['cat'] for p in out))
print('no coords:', [p['ko'] for p in out if not p.get('ll')][:40])
