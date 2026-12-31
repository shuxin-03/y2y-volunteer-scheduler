"""Load and validate staff-editable scheduling configuration."""
import json
from pathlib import Path

from models import normalize, reserved


def read_json(path):
    """Reject duplicate JSON keys rather than silently keeping the last one."""
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON key: {key}')
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique_pairs)


def read_config(path):
    """Reject typos and impossible capacities before passing rules to the solver.

    An experience target may exceed regular capacity: it is a soft target and
    the coverage report will flag the unavoidable shortfall.
    """
    config = read_json(Path(path))
    if not isinstance(config, dict) or not config:
        raise ValueError('Shift configuration must be a nonempty JSON object')
    seen = set()
    allowed = {'capacity', 'partners', 'reserved', 'experience_target', 'experience_priority'}
    for shift, rule in config.items():
        name = normalize(shift)
        if not name or name in seen or shift.startswith(('=', '+', '-', '@')):
            raise ValueError(f'Invalid or duplicate shift name: {shift!r}')
        seen.add(name)
        if not isinstance(rule, dict) or 'capacity' not in rule:
            raise ValueError(f'Missing capacity or invalid shift rule: {shift}')
        unknown = rule.keys() - allowed
        if unknown:
            raise ValueError(f'Unknown configuration fields for {shift}: {sorted(unknown)}')
        groups = rule.get('partners', {})
        if not isinstance(groups, dict) or any(
            not normalize(group) or type(count) is not int or count < 0
            for group, count in groups.items()
        ):
            raise ValueError(f'Invalid partner reservations: {shift}')
        if 'partners' in rule and 'reserved' in rule:
            raise ValueError(f'Use partners OR reserved, not both: {shift}')
        cap = rule['capacity']
        r = reserved(rule)
        # One column is used for the shift name in Excel (16,384 column limit).
        if type(cap) is not int or type(r) is not int or not 0 <= r <= cap <= 16383:
            raise ValueError(f'Invalid capacity/reservations: {shift}')
        priority = rule.get('experience_priority', 1)
        if type(priority) is not int or priority < 1:
            raise ValueError(f'Invalid experience priority: {shift}')
        t = rule.get('experience_target', min(1, cap))
        if type(t) is not int or not 0 <= t <= cap:
            raise ValueError(f'Invalid experience target: {shift}')
    return config
