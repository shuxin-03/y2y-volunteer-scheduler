# Semester handoff checklist

Incoming volunteer directors can follow this checklist without editing Python.

## Before opening applications

- [ ] Confirm semester dates, application deadline and confirmation date in FormAssembly.
- [ ] Keep the existing availability fields and choices; verify all required questions and date validation.
- [ ] Confirm the minimum age and eligibility cutoff date.
- [ ] Test a fictional submission in a safe environment and inspect the exported CSV.
- [ ] Confirm shift capacities, 4Boston/HMS/HSDM reservations and experience targets in `shifts.json`.

## Before generating the draft

- [ ] Filter FormAssembly to this cycle and completed, non-test applications.
- [ ] Save the export in staff-only storage; record the export date and cutoff.
- [ ] Record explicit substitute-only requests in `Volunteer Type`; do not assume consent from old labels.
- [ ] Activate the virtual environment and run `python -m unittest -v`.
- [ ] Run the scheduler with an explicit `--as-of` and a private output filename.

## Before publishing any assignments

- [ ] Review Run Summary and make sure record counts and the eligibility date match expectations.
- [ ] Resolve age verification and identity issues; never schedule minors or unverified ages.
- [ ] Confirm any inferred aliases before using historical results.
- [ ] Review vacancies and experience shortfalls with shelter leadership.
- [ ] Confirm actual partner rosters, ages and onboarding; reserved seats are not filled seats.
- [ ] Review special circumstances, PBHA requirements, training and commitment outside the tool.
- [ ] Confirm waitlist/substitute consent and availability before offering coverage shifts.
- [ ] Send only the appropriate information to individual volunteers, using approved staff systems.
- [ ] Store the reviewed draft, policy configuration and decision notes privately under Y2Y's retention rules.

## GitHub handoff

Share the repository and this guide with the next director. Review `git status` before committing. Never commit private exports, generated schedules, birth dates, emails, form HTML snapshots, XML reports, or credentials. `.gitignore` is a safeguard, not a security boundary. Only fictional examples belong in the repository.
