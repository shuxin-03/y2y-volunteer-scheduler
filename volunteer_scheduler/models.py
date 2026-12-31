"""Shared data model and scheduling policy helpers (no third-party dependencies)."""
from dataclasses import dataclass, field

def normalize(value):
    """Normalize a label without changing the original display text."""
    return ' '.join(str(value if value is not None else '').split()).casefold()


@dataclass
class Volunteer:
    """One application; row is a unique import reference, not a database ID.

    Preferences maps a canonical shift name to a rank (1 is most preferred).
    Keep only age status, not the raw birth date or contact details.
    """
    row: int
    name: str
    preferences: dict[str, int]
    notes: list[str] = field(default_factory=list)
    experience: str = 'unknown'
    role: str = 'weekly'
    role_source: str = 'Default weekly application'
    age_status: str = 'unknown'  # Fail closed until adulthood is established.


def reserved(rule):
    """Number of seats unavailable to general applicants."""
    return sum(rule['partners'].values()) if 'partners' in rule else rule.get('reserved',0)


def target(rule, default):
    """Return the configured soft experience goal (or a bounded fallback)."""
    return rule.get('experience_target', min(default,rule['capacity']))


def identity_ok(v):
    """Hold ambiguous names for human review, rather than merging people."""
    return not any(n.startswith(('Missing first','Duplicate name')) for n in v.notes)
