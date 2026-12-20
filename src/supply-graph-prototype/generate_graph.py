"""
Build a FICTIONAL supply-chain graph on top of the facilities exported from a
local Open Supply Hub database (data/facilities.csv).

The facilities (OS ID, name, address, coordinates) come from OS Hub's local
fixtures. Every tier and every supplier relationship below is INVENTED:
tiers are guessed from keywords in the facility name (or assigned at random
when the name says nothing), and edges are drawn at random, preferring
suppliers in the same country and nearby. Nothing here describes a real
business relationship.

Usage:
    python3 generate_graph.py            # writes data/graph.json and index.html
"""

import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

from similarity import Recommender

ROOT = Path(__file__).resolve().parent
SEED = 42  # fixed, so the same graph comes out every run

TIERS = {
    0: 'Marca (comprador)',
    1: 'Producto terminado',
    2: 'Procesos y componentes',
    3: 'Materiales (tela, cuero, hule)',
    4: 'Materia prima',
}

# Keyword -> tier, checked in this order (first hit wins).
KEYWORD_TIERS = [
    (2, ['PRINT', 'EMBROID', 'DYE', 'WASH', 'LABEL', 'PACKAG', 'ACCESSOR',
         'ZIPPER', 'BUTTON', 'TRIM']),
    (3, ['TEXTILE', 'KNIT', 'WEAV', 'FABRIC', 'LEATHER', 'TANNER', 'RUBBER',
         'PLASTIC', 'SPINN', 'YARN', 'MILL']),
    (1, ['GARMENT', 'APPAREL', 'SHOE', 'FOOTWEAR', 'FASHION', 'CLOTHING',
         'SPORT', 'BAG', 'TOY', 'HOME', 'WEAR']),
]

# Share of facilities whose name gives no hint, per tier. Tier 4 only ever
# comes from here: OS Hub's fixtures contain no farms or raw-material sites.
UNKNOWN_TIER_WEIGHTS = {1: 0.35, 2: 0.2, 3: 0.25, 4: 0.2}

# Fictional brands at tier 0 (deliberately not real brand names).
BRANDS = ['Marca Demo Aurora', 'Marca Demo Boreal', 'Marca Demo Cénit',
          'Marca Demo Delta', 'Marca Demo Eclipse', 'Marca Demo Faro']

# Fictional statuses, modelled on how OS Hub marks a location (see the
# README): share of facilities given each one. The rest are 'active'.
STATUS_SHARES = [
    ('closed', 0.08),     # Facility.is_closed = True
    ('moved', 0.02),      # Facility.new_os_id set / FacilityAlias MERGE
    ('retired', 0.02),    # FacilityAlias NOT_A_FACILITY (API answers 410)
    ('candidate', 0.04),  # Facility.is_candidate = True (unconfirmed)
]
# Statuses that make a location unusable as a supplier.
UNAVAILABLE = {'closed', 'moved', 'retired'}

# (buyer tier, supplier tier, min suppliers, max suppliers)
EDGE_RULES = [
    (1, 2, 0, 2),
    (1, 3, 1, 3),
    (2, 3, 1, 2),
    (3, 4, 1, 2),
]


def guess_tier(name, rng):
    upper = name.upper()
    for tier, words in KEYWORD_TIERS:
        if any(w in upper for w in words):
            return tier, 'nombre'
    tiers, weights = zip(*UNKNOWN_TIER_WEIGHTS.items())
    return rng.choices(tiers, weights)[0], 'aleatorio'


def distance_km(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians,
                                 (a['lat'], a['lng'], b['lat'], b['lng']))
    h = (math.sin((lat2 - lat1) / 2) ** 2 +
         math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def pick_suppliers(buyer, candidates, k, rng):
    """Random suppliers, weighted toward the same country and nearby."""
    if not candidates or k == 0:
        return []
    weights = []
    for c in candidates:
        w = 1 / (1 + distance_km(buyer, c) / 300)
        if c['country'] == buyer['country']:
            w *= 6
        weights.append(w)
    chosen = set()
    for _ in range(k * 4):
        if len(chosen) == k:
            break
        chosen.add(rng.choices(range(len(candidates)), weights)[0])
    return [candidates[i] for i in chosen]


def assign_statuses(nodes, by_tier):
    """
    Give every facility a fictional status. Uses its own random stream, so
    the tiers and edges stay the same as without statuses.
    """
    rng = random.Random(SEED + 1)
    for n in nodes:
        n['status'] = 'active'
        n['new_os_id'] = None
        roll, acc = rng.random(), 0.0
        for status, share in STATUS_SHARES:
            acc += share
            if roll < acc:
                n['status'] = status
                break

    # A moved location lives on under another OS ID: point it at an active
    # one of the same tier, preferring the same country.
    for n in nodes:
        if n['status'] != 'moved':
            continue
        pool = [m for m in by_tier[n['tier']]
                if m['status'] == 'active' and m['id'] != n['id']]
        same_country = [m for m in pool if m['country'] == n['country']]
        n['new_os_id'] = rng.choice(same_country or pool)['id']


def add_recommendations(nodes, by_tier):
    """Top replacements for every unavailable facility (see similarity.py)."""
    recommender = Recommender(nodes)
    for n in nodes:
        n['recommendations'] = []
        # Moved facilities are redirected to their new OS ID instead.
        if n['status'] not in UNAVAILABLE or n['status'] == 'moved':
            continue
        candidates = [m['id'] for m in by_tier[n['tier']]
                      if m['status'] not in UNAVAILABLE]
        n['recommendations'] = recommender.recommend(n['id'], candidates)


def main():
    rng = random.Random(SEED)

    nodes = []
    with open(ROOT / 'data' / 'facilities.csv', newline='') as f:
        for row in csv.DictReader(f):
            tier, tier_source = guess_tier(row['name'], rng)
            nodes.append({
                'id': row['os_id'],
                'name': row['name'],
                'address': row['address'],
                'country': row['country_code'],
                'lat': float(row['lat']),
                'lng': float(row['lng']),
                'contributors': [c for c in row['contributors'].split(';') if c],
                'tier': tier,
                'tier_source': tier_source,
            })

    by_tier = defaultdict(list)
    for n in nodes:
        by_tier[n['tier']].append(n)

    edges = set()
    for buyer_tier, supplier_tier, lo, hi in EDGE_RULES:
        for buyer in by_tier[buyer_tier]:
            k = rng.randint(lo, hi)
            for s in pick_suppliers(buyer, by_tier[supplier_tier], k, rng):
                edges.add((buyer['id'], s['id']))

    # Brands buy finished goods: 15-40 tier-1 facilities each.
    brand_nodes = []
    for i, brand in enumerate(BRANDS):
        brand_id = f'BRAND-{i + 1}'
        brand_nodes.append({
            'id': brand_id, 'name': brand, 'address': '(marca ficticia)',
            'country': '', 'lat': None, 'lng': None, 'contributors': [],
            'tier': 0, 'tier_source': 'ficticio',
            'status': 'active', 'new_os_id': None, 'recommendations': [],
        })
        for s in rng.sample(by_tier[1], min(len(by_tier[1]),
                                            rng.randint(15, 40))):
            edges.add((brand_id, s['id']))

    assign_statuses(nodes, by_tier)
    add_recommendations(nodes, by_tier)

    graph = {
        'disclaimer': ('Prototipo: los OS IDs y fábricas vienen de los datos '
                       'de prueba de un Open Supply Hub local; los niveles, '
                       'los estados y las relaciones proveedor-cliente son '
                       'INVENTADOS.'),
        'unavailable': sorted(UNAVAILABLE),
        'tiers': TIERS,
        'nodes': brand_nodes + nodes,
        # buyer -> supplier ("buyer compra a supplier")
        'edges': [{'buyer': b, 'supplier': s} for b, s in sorted(edges)],
    }

    out = ROOT / 'data' / 'graph.json'
    out.write_text(json.dumps(graph, ensure_ascii=False))

    template = (ROOT / 'template.html').read_text()
    # Escape "</" so no value in the data can close the <script> element.
    payload = json.dumps(graph, ensure_ascii=False).replace('</', '<\\/')
    html = template.replace('/*__GRAPH_DATA__*/null', payload)
    (ROOT / 'index.html').write_text(html)

    counts = {t: len(by_tier[t]) for t in sorted(by_tier)}
    by_name = sum(1 for n in nodes if n['tier_source'] == 'nombre')
    print(f'Nodos: {len(graph["nodes"])} '
          f'({len(brand_nodes)} marcas + {len(nodes)} fábricas)')
    print(f'Fábricas por nivel: {counts}')
    print(f'Nivel deducido del nombre: {by_name}, aleatorio: '
          f'{len(nodes) - by_name}')
    print(f'Aristas: {len(graph["edges"])}')
    statuses = defaultdict(int)
    for n in nodes:
        statuses[n['status']] += 1
    print(f'Estados: {dict(statuses)}')
    print(f'Escrito: {out} y {ROOT / "index.html"}')


if __name__ == '__main__':
    main()
