import json
from functools import lru_cache
from pathlib import Path

STREETS_FILE = Path(__file__).resolve().parent / 'data' / 'bishkek_streets.json'
MIN_QUERY = 2
LIMIT = 8


def normalize(value):
    return ' '.join(str(value).lower().replace('ё', 'е').split())


@lru_cache(maxsize=1)
def streets():
    rows = json.loads(STREETS_FILE.read_text(encoding='utf-8'))
    return [
        {
            'name': row['n'],
            'name_ky': row['k'],
            'lines': row['c'],
            'rank': row.get('r', 9),
            'search': normalize(f"{row['n']} {row['k']}"),
            'words': normalize(f"{row['n']} {row['k']}").split(),
        }
        for row in rows
    ]


def find_streets(query, limit=LIMIT):
    text = normalize(query)[:60]
    if len(text) < MIN_QUERY:
        return []
    words = text.split()
    found = []
    for street in streets():
        if not all(word in street['search'] for word in words):
            continue
        starts = any(part.startswith(words[0]) for part in street['words'])
        numbered = any(char.isdigit() for char in street['name'])
        found.append((0 if starts else 1, numbered, street['rank'], len(street['name']), street['name'], street))
    found.sort(key=lambda row: row[:5])
    return [
        {'name': street['name'], 'name_ky': street['name_ky'], 'lines': street['lines']}
        for *_, street in found[:limit]
    ]
