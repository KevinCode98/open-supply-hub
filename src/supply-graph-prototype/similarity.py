"""
Recommend replacements for a production location that is no longer
available.

The shape follows OS Hub's dedupe-hub matcher
(src/dedupe-hub/api/app/matching/matcher/gazeteer/gazetteer_train.py),
which compares three fields: country (Exact), name (String) and address
(String), and combines the per-field scores with learned weights.

Here:

- Blocking: only locations of the same tier, which do the same kind of
  work, are candidates, the way dedupe only scores pairs that share a
  blocking predicate.
- Per-field similarity: cosine similarity of TF-IDF vectors of character
  3-grams for name and address (dedupe uses affine gap distance for
  String fields; character n-grams are similarly forgiving of typos and
  word order), exact match for country, and a distance decay for
  location, which dedupe does not use.
- Combination: fixed weights. dedupe learns its weights by logistic
  regression from labelled pairs; there are no labelled "good
  replacement" pairs, so these are set by hand.

Note the difference in question: dedupe asks "is this the same
location?", while this asks "which available location is most like it?".
A near-perfect name score therefore usually means an active duplicate
record of the same location, which is flagged.
"""

import math
import re
from collections import Counter

WEIGHTS = {'name': 0.35, 'address': 0.25, 'location': 0.25, 'country': 0.15}

# Distance (km) at which the location score falls to 1/e.
DISTANCE_SCALE_KM = 300

# Name score above which the candidate is probably the same location.
DUPLICATE_NAME_SCORE = 0.85

# Words that say what kind of company it is, not which one.
LEGAL_WORDS = {
    'CO', 'COMPANY', 'CORP', 'CORPORATION', 'INC', 'LTD', 'LIMITED', 'LLC',
    'PVT', 'PRIVATE', 'PLC', 'SA', 'SAS', 'CV', 'DE', 'SRL', 'GMBH', 'PT',
    'JSC', 'JOINT', 'STOCK', 'THE', 'AND',
}


def normalize(text):
    words = re.sub(r'[^0-9A-Z]+', ' ', (text or '').upper()).split()
    return ' '.join(w for w in words if w not in LEGAL_WORDS)


def trigrams(text):
    padded = f'  {normalize(text)}  '
    return Counter(padded[i:i + 3] for i in range(len(padded) - 2))


class TfidfIndex:
    """TF-IDF vectors of character 3-grams, L2-normalised."""

    def __init__(self, docs):
        counts = {key: trigrams(text) for key, text in docs.items()}
        df = Counter(g for c in counts.values() for g in c)
        n = len(counts)
        self.idf = {g: math.log((1 + n) / (1 + d)) + 1 for g, d in df.items()}
        self.vectors = {key: self._weigh(c) for key, c in counts.items()}

    def _weigh(self, counts):
        vec = {g: tf * self.idf.get(g, 0.0) for g, tf in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def cosine(self, a, b):
        va, vb = self.vectors[a], self.vectors[b]
        if len(va) > len(vb):
            va, vb = vb, va
        return sum(v * vb.get(g, 0.0) for g, v in va.items())


def distance_km(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians,
                                 (a['lat'], a['lng'], b['lat'], b['lng']))
    h = (math.sin((lat2 - lat1) / 2) ** 2 +
         math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


class Recommender:
    def __init__(self, facilities):
        self.facilities = {f['id']: f for f in facilities}
        self.names = TfidfIndex({f['id']: f['name'] for f in facilities})
        self.addresses = TfidfIndex({f['id']: f['address']
                                     for f in facilities})

    def score(self, a_id, b_id):
        a, b = self.facilities[a_id], self.facilities[b_id]
        km = distance_km(a, b)
        parts = {
            'name': self.names.cosine(a_id, b_id),
            'address': self.addresses.cosine(a_id, b_id),
            'location': math.exp(-km / DISTANCE_SCALE_KM),
            'country': 1.0 if a['country'] == b['country'] else 0.0,
        }
        total = sum(WEIGHTS[k] * v for k, v in parts.items())
        return total, parts, km

    def recommend(self, facility_id, candidate_ids, limit=5):
        """
        The `limit` best candidates for `facility_id`, best first. Each is
        a dict with the OS ID, total score, per-field scores and distance.
        """
        results = []
        for cid in candidate_ids:
            if cid == facility_id:
                continue
            total, parts, km = self.score(facility_id, cid)
            results.append({
                'id': cid,
                'score': round(total, 4),
                'parts': {k: round(v, 4) for k, v in parts.items()},
                'km': round(km, 1),
                'likely_duplicate': parts['name'] >= DUPLICATE_NAME_SCORE,
            })
        results.sort(key=lambda r: r['score'], reverse=True)
        return results[:limit]
