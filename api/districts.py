import json
from functools import lru_cache
from pathlib import Path

DISTRICTS = (
    ('leninsky', 'Ленинский', 'Ленин'),
    ('oktyabrsky', 'Октябрьский', 'Октябрь'),
    ('pervomaisky', 'Первомайский', 'Биринчи май'),
    ('sverdlovsky', 'Свердловский', 'Свердлов'),
)

DISTRICT_CHOICES = [(key, f'{name} район') for key, name, _ in DISTRICTS]

GEOMETRY_FILE = Path(__file__).resolve().parent / 'data' / 'bishkek_districts.json'


@lru_cache(maxsize=1)
def district_shapes():
    rings = json.loads(GEOMETRY_FILE.read_text(encoding='utf-8'))
    return [
        {'id': key, 'name': name, 'name_ky': name_ky, 'rings': rings[key]}
        for key, name, name_ky in DISTRICTS
    ]
