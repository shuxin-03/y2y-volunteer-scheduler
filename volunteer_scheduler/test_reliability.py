"""Independent checks for input safety and the complete objective hierarchy."""
import csv
import itertools
import random
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

from applications import read_volunteers
from config import read_config
from models import Volunteer, reserved, target
from optimizer import optimize, validate
from reporting import write_schedule
from test_csv_input import HEADERS, applicant

ROOT = Path(__file__).resolve().parent
CUTOFF = date(2027, 1, 25)


def objective(people, rules, assignments):
    """Independent reference score: lower tuples are better, no MILP involved."""
    tiers = sorted({rule.get('experience_priority', 1) for rule in rules.values()})
    deficits = dict.fromkeys(tiers, 0)
    returning = 0
    rank_sum = 0
    for shift, rule in rules.items():
        members = [v for v in people if assignments.get(v.row) == shift]
        experienced = sum(v.experience == 'returning' for v in members)
        deficits[rule.get('experience_priority', 1)] += max(0, target(rule, 1) - experienced)
        returning += experienced
        rank_sum += sum(v.preferences[shift] for v in members)
    return (-len(assignments), *(deficits[tier] for tier in tiers), -returning, rank_sum)


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_optimizer_against_exhaustive_search(self):
        # Small reproducible problems can be solved by enumeration; this checks
        # every objective, not just whether the MILP returns a feasible schedule.
        rng = random.Random(42)
        for case in range(20):
            rules = {
                'A': {'capacity': 2, 'experience_target': 2, 'experience_priority': 1},
                'B': {'capacity': 2, 'partners': {'Partner': 1}, 'experience_priority': 2},
                'C': {'capacity': 1, 'experience_priority': 3},
            }
            people = []
            for row in range(1, 6):
                shifts = rng.sample(list(rules), rng.randrange(4))
                people.append(Volunteer(row, f'Person {row}', dict(zip(shifts, range(1, 4))),
                                        experience=rng.choice(['returning', 'new']), age_status='adult'))
            best = None
            for choices in itertools.product(*[(None, *v.preferences) for v in people]):
                if any(choices.count(shift) > rule['capacity'] - reserved(rule)
                       for shift, rule in rules.items()):
                    continue
                candidate = {v.row: shift for v, shift in zip(people, choices) if shift is not None}
                score = objective(people, rules, candidate)
                best = score if best is None else min(best, score)
            with self.subTest(case=case):
                self.assertEqual(objective(people, rules, optimize(people, rules)), best)

    def test_duplicate_source_ids_rejected(self):
        people = [Volunteer(1, 'One', {}, age_status='adult'),
                  Volunteer(1, 'Two', {}, age_status='adult')]
        with self.assertRaisesRegex(ValueError, 'Duplicate applicant source row'):
            optimize(people, {'A': {'capacity': 1}})

    def test_unknown_assignment_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Unknown assigned shift'):
            validate([], {}, {1: 'A'})

    def test_config_validation_and_capacity_above_seven(self):
        path = self.root / 'shifts.json'
        path.write_text('{"A":{"capacity":8}}')
        self.assertEqual(read_config(path)['A']['capacity'], 8)
        for bad in ('[]', '{}', '{"A":{}}', '{"A":{"capacity":true}}',
                    '{"A":{"capacity":1,"reserved":true}}',
                    '{"A":{"capacity":1,"partnres":{}}}',
                    '{"A":{"capacity":1,"capacity":2}}',
                    '{"A":{"capacity":1,"reserved":0,"partners":{}}}'):
            path.write_text(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_config(path)

    def test_short_csv_record_and_unlabeled_data(self):
        path = self.root / 'bad.csv'
        for head, row, error in [(HEADERS, applicant('Test', '2000-01-01')[:-1], 'expected'),
                                 (HEADERS + [''], applicant('Test', '2000-01-01') + ['unexpected'], 'empty header')]:
            with path.open('w', newline='', encoding='utf-8') as f:
                csv.writer(f).writerows([head, row])
            with self.assertRaisesRegex(ValueError, error):
                read_volunteers(path, 'ignored', {'Monday Breakfast': {'capacity': 1}}, as_of=CUTOFF)

    def test_incomplete_csv_record_kept_for_review(self):
        path = self.root / 'partial.csv'
        row = [''] * len(HEADERS)
        row[HEADERS.index('Date of Birth:')] = '2000-01-01'
        with path.open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([HEADERS, row])
        people = read_volunteers(path, 'ignored', {'A': {'capacity': 1}}, as_of=CUTOFF)
        self.assertEqual(len(people), 1)
        self.assertEqual(optimize(people, {'A': {'capacity': 1}}), {})

    def test_report_never_writes_formula_cells(self):
        path = self.root / 'output.xlsx'
        person = Volunteer(2, '=1+1', {'A': 1}, age_status='adult')
        write_schedule(path, [person], {'A': {'capacity': 1}}, {2: 'A'})
        workbook = load_workbook(path)
        try:
            self.assertTrue(all(cell.data_type != 'f' for ws in workbook for row in ws for cell in row))
        finally:
            workbook.close()

    def test_distributed_examples_are_equivalent(self):
        rules = read_config(ROOT / 'shifts.json')
        csv_people = read_volunteers(ROOT / 'example_input.csv', 'ignored', rules, as_of=CUTOFF)
        xlsx_people = read_volunteers(ROOT / 'example_input.xlsx', 'Contact(FormAssembly)', rules, as_of=CUTOFF)
        self.assertEqual(csv_people, xlsx_people)
        self.assertEqual(optimize(csv_people, rules), optimize(xlsx_people, rules))
        self.assertTrue(any(v.age_status == 'unknown' for v in csv_people))
        self.assertTrue(any(v.age_status == 'minor' for v in csv_people))

    def test_cli_protects_input_and_reports_bad_config(self):
        path = self.root / 'bad.json'
        path.write_text('{}')
        source = ROOT / 'example_input.xlsx'
        before = source.read_bytes()
        for args, error in [(['--output', str(source)], 'Output must differ'),
                            (['--config', str(path)], 'nonempty JSON object')]:
            run = subprocess.run([sys.executable, str(ROOT / 'scheduler.py'), str(source), *args],
                                 cwd=self.root, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn(error, run.stderr)
            self.assertNotIn('Traceback', run.stderr)
        self.assertEqual(source.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
