"""Adapters for the observed FormAssembly legacy export layout and choice IDs.

Keep vendor-specific schema repair separate from eligibility and optimization.
"""
from itertools import chain
from pathlib import Path

from config import read_json
from models import normalize as key

RANKS = ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth')
PREFERENCE_HEADERS = tuple(f'{rank} preference availability:' for rank in RANKS)
EXPERIENCE = 'Have you ever been a weekly volunteer at Y2Y before?'


def repair_legacy_layout(header, rows):
    """Repair only the observed 6-column insertion defect, never arbitrary offsets.

    In affected reports the ranked responses appear immediately before experience,
    while their headings are omitted or appended after Ip Address. In the latter
    case the appended labeled columns are empty. Verify these anchors on every row.
    """
    labels = list(map(key, header))
    anchors = {16: 'Number of Volunteers in Group:', 17: EXPERIENCE,
               20: 'Form Name', 33: 'Response Id', 35: 'Ip Address'}
    if len(labels) < 36 or any(labels[i] != key(v) for i, v in anchors.items()):
        return header, rows
    first = next(rows, None)
    if first is None:
        return header, iter(())
    rows = chain((first,), rows)
    if len(first) != len(header) + 6:
        return header, rows
    pref_keys = list(map(key, PREFERENCE_HEADERS))
    appended = labels[36:42] == pref_keys
    if not appended and any(p in labels for p in pref_keys):
        raise ValueError('Unexpected FormAssembly preference header layout; re-export or review the schema')
    fixed = list(header)
    if appended:
        fixed[36:42] = [f'Unused legacy preference column {i}' for i in range(1, 7)]
    fixed[17:17] = PREFERENCE_HEADERS

    def checked():
        for row in rows:
            if (len(row) != len(fixed) or key(row[23]) not in ('yes', 'no', '')
                    or key(row[26]) != 'y2y harvard square weekly volunteer application'
                    or not str(row[39]).strip().isdigit()
                    or (appended and any(key(v) for v in row[42:48]))):
                raise ValueError('Unexpected FormAssembly legacy row layout; cannot safely align preference columns')
            yield row
    return fixed, checked()


def load_aliases(path=None):
    """Load explicit rank-specific aliases; a verified map may be supplied by staff."""
    path = Path(path) if path else Path(__file__).with_name('formassembly_aliases.json')
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError('Alias map must be a JSON object')
    aliases = {}
    for rank, entries in raw.items():
        if rank not in ('1', '2', '3', '4', '5', '6') or not isinstance(entries, dict):
            raise ValueError('Alias map must be keyed by preference rank 1-6')
        for alias, item in entries.items():
            if (not alias.startswith('tfa_') or not isinstance(item, dict)
                    or not isinstance(item.get('shift'), str)
                    or type(item.get('verified')) is not bool):
                raise ValueError(f'Invalid alias entry: {alias}')
            aliases[int(rank), alias] = item
    return aliases
