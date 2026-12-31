"""Sparse mixed-integer optimization; no file I/O or Excel-specific logic."""
from collections import Counter, defaultdict

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, csr_matrix, vstack

from models import identity_ok, reserved, target


def optimize(volunteers, config, experience_target=1, prioritize_returning=True):
    """Solve exact lexicographic MILPs, using only feasible volunteer-shift edges.

    Objective order: placements, each experience tier (ascending priority),
    returning placements, then total preference rank. Each optimal objective is
    fixed as an equality before the next solve; no arbitrary weighted tradeoffs.
    """
    validate(volunteers, config, {})
    eligible = [v for v in volunteers if v.role == 'weekly' and v.age_status == 'adult' and identity_ok(v)]
    # Sparse variables: no variable for an unavailable or fully reserved shift.
    edges = [(v, s, r) for v in eligible for s, r in v.preferences.items()
             if s in config and config[s]['capacity'] > reserved(config[s])]
    if not edges:
        return {}
    shifts = list(config)
    # Variables 0..edge_count-1 are binary assignments. The remaining
    # variables are one integer experience-shortfall value per shift.
    edge_count = len(edges)
    variable_count = edge_count + len(shifts)
    by_vol, by_shift, experienced = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, (v, s, _) in enumerate(edges):
        by_vol[v.row].append(i)
        by_shift[s].append(i)
        if v.experience == 'returning':
            experienced[s].append(i)

    # Build the constraint matrix directly in sparse coordinate form.
    row_ids, col_ids, low, high = [], [], [], []
    def add(ids, lo, hi):
        row_ids.extend([len(low)] * len(ids))
        col_ids.extend(ids)
        low.append(lo)
        high.append(hi)

    for ids in by_vol.values():
        add(ids, 0, 1)  # At most one assignment per volunteer.
    for j, s in enumerate(shifts):
        add(by_shift[s], 0, config[s]['capacity'] - reserved(config[s]))
        # d_s is an integer slack variable for missing returning volunteers.
        # Partner reservations are NOT individual experienced volunteers.
        add(experienced[s] + [edge_count+j], target(config[s], experience_target), np.inf)
    matrix = coo_matrix((np.ones(len(row_ids)), (row_ids, col_ids)),
                        shape=(len(low), variable_count)).tocsr()
    upper = np.array([1]*edge_count + [target(config[s], experience_target) for s in shifts])
    bounds = Bounds(np.zeros(variable_count), upper)
    integrality = np.ones(variable_count, dtype=int)
    placement = np.array([-1]*edge_count + [0]*len(shifts), dtype=float)
    returning = np.array([-int(v.experience == 'returning') for v, _, _ in edges]
                         + [0]*len(shifts), dtype=float)
    rank = np.array([r for _, _, r in edges] + [0]*len(shifts), dtype=float)
    tiers = sorted({config[s].get('experience_priority', 1) for s in shifts})
    objectives = [placement]
    for tier in tiers:
        deficit = np.zeros(variable_count)
        for j, s in enumerate(shifts):
            if config[s].get('experience_priority', 1) == tier:
                deficit[edge_count+j] = 1
        objectives.append(deficit)
    if prioritize_returning:
        objectives.append(returning)
    objectives.append(rank)

    # Each pass locks in the previous optimum, then solves the next priority.
    # A lower-level preference can never trade away a higher-level result.
    for c in objectives:
        # Zero objectives have no effect; avoid an unnecessary solver call.
        if not np.any(c):
            continue
        res = milp(c, integrality=integrality, bounds=bounds,
                   constraints=LinearConstraint(matrix, low, high),
                   options={'mip_rel_gap': 0.0})
        if not res.success:
            raise RuntimeError(f'Optimizer did not prove an optimum: {res.message}')
        # Every objective is integer-valued. Rounding removes tiny floating
        # point noise from the solver before fixing the optimum as a constraint.
        optimum = round(float(c @ res.x))
        matrix = vstack([matrix, csr_matrix(c.reshape(1, -1))], format='csr')
        low.append(optimum)
        high.append(optimum)
    assignments = {}
    for i, (volunteer, shift, _) in enumerate(edges):
        if res.x[i] > 0.5:
            if volunteer.row in assignments:
                raise RuntimeError('Solver returned multiple shifts for one applicant')
            assignments[volunteer.row] = shift
    validate(volunteers, config, assignments)
    return assignments


def validate(volunteers, config, assignments):
    """Independently enforce the hard assignment constraints before exporting."""
    by_row = {v.row: v for v in volunteers}
    if len(by_row) != len(volunteers):
        raise ValueError('Duplicate applicant source row IDs')
    for shift, count in Counter(assignments.values()).items():
        if shift not in config:
            raise ValueError(f'Unknown assigned shift: {shift}')
        if count > config[shift]['capacity'] - reserved(config[shift]):
            raise ValueError(f'Capacity violation: {shift}')
    for row, shift in assignments.items():
        v = by_row.get(row)
        if (v is None or shift not in v.preferences or v.role != 'weekly'
                or v.age_status != 'adult' or not identity_ok(v)):
            raise ValueError(f'Invalid assignment for source row {row}')
