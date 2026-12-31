# Developer guide

## Code map

| File | Responsibility |
|---|---|
| `scheduler.py` | CLI and orchestration; public imports retained for older scripts |
| `applications.py` | CSV/XLSX reading, validation, age/role classification, preference normalization |
| `models.py` | Volunteer data model, normalization and policy helpers |
| `config.py` | JSON parsing and configuration validation |
| `optimizer.py` | Sparse MILP, objective hierarchy and assignment validation |
| `reporting.py` | Staff workbook, status routing, coverage and safe output |
| `formassembly.py` | Vendor-specific layout repair and alias decoding support |
| `shifts.json` | Editable capacities, partner reservations and experience tiers |
| `formassembly_aliases.json` | Explicit verified and inferred choice ID mappings |
| `test_*.py` | Automated regression, policy and reliability tests |
| `.github/workflows/tests.yml` | Automated tests on GitHub pushes and pull requests |

The input reader is independent of the optimization engine. It creates `Volunteer` objects containing a source record number, name, preference dictionary, age status, experience, role and review notes. It deliberately does not retain emails or raw birth dates. Source row is a per-import reference, not a verified persistent identity. The program assumes listed preferences indicate availability and one assignment per person. Duplicate names and missing first/last names are held for review; distinguish genuine same-name applicants with staff verification before scheduling. A volunteer who has ever been a weekly volunteer is considered returning, not necessarily currently trained.

## Optimization, in plain English

For each eligible adult weekly applicant and each available configured shift, create a binary variable `x[v,s]`. No variables exist for unavailable shifts or zero regular capacity. Each volunteer has a constraint `sum(x[v,s]) <= 1`; each shift has `sum(x[v,s]) <= capacity - reserved`. Each shift also has an integer slack variable `d[s]` so that `sum(returning assignments) + d[s] >= experience_target`. This makes experience a soft target, even when there is no available returning volunteer. Partner placeholders do not contribute to this sum.

SciPy's `milp` uses sparse matrices to avoid allocating dense grids of zeros. The solver minimizes the following vectors in sequence: negative placement count, shortfall for each tier in ascending order, negative returning count, and total preference rank. Each integer optimum is fixed as an equality constraint before solving the next objective. Relative MIP gap is zero; failure to obtain a successful optimal result stops the run. The independent assignment validator checks source IDs, capacity, availability, role, age and identity flags. Different solver versions or equally optimal solutions may change exact placements without changing objective values.

## Safe maintenance

- Edit `shifts.json` for ordinary policy changes, not solver code. `partners` is preferred; the older `reserved` integer is still supported, but the two cannot be combined. Duplicate JSON keys, unknown rule names, and invalid capacities are rejected. Configurations with more than seven places are supported within Excel's column limit.
- Add a new input method only in the import layer. Keep the same volunteer model and eligibility checks. Use fictional fixtures, not real response files.
- To change age policy, modify classification, tests, and the operational instructions together. Do not relax age checks for substitutes or waitlisted applicants.
- To change objective priorities, edit `optimizer.py`, update policy tests and the README. Higher-level goals must be fixed before lower-level ones. `--no-returning-priority` is an experimental option; it does not disable experience tiers.
- To add report columns, edit `reporting.py` and relevant report tests. Keep DOBs and contact details out of generated reports. File writes are atomic; formula-like input is stored as text.

## Tests and verification

Run `python -m unittest -v` from the repository root. The tests cover current and legacy export formats, verified alias mappings, malformed inputs, CSV/XLSX equivalence, age and role routing, configuration validation, reservations, preference and experience priorities, safe output and CLI failures. The reliability suite independently enumerates all feasible assignments for 20 small seeded scenarios and checks the complete lexicographic score against the solver. This is a stronger test of mathematical behavior than checking only selected examples.

The latest local run used Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0 and openpyxl 3.1.5. The supported dependency ranges are in `requirements.txt`. GitHub Actions is configured for automated testing; its hosted run has not been verified here. Use `python -m unittest -v` after every change. Review both fictional output formats and a sanitized test export before accepting a form change. Never commit private regression data.

The current optimizer is designed for approximately hundreds of applicants and 28 weekly shifts. Sparse feasible edges and skipped zero objectives reduce unnecessary work, but no large-scale performance guarantee or formal proof of the complete implementation is claimed. The tool is not a deployment/notification system, cannot verify the truth of submitted ages or actual availability, and does not import actual partner rosters. No automated selection based on essays, training/administrative checks, overflow, locked assignments, multiple weekly assignments, API/LLM integration, cycle filtering or XML import is implemented.
