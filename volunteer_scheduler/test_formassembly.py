"""Synthetic regression cases for legacy exports and rank-specific aliases."""
import csv
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from formassembly import PREFERENCE_HEADERS, EXPERIENCE, load_aliases
from scheduler import read_volunteers, optimize

CONFIG = {s: {'capacity': 2} for s in ('Monday Breakfast', 'Monday Dinner', 'Monday Evening')}
CUTOFF = date(2026, 9, 1)


def legacy_rows(appended=True, alias='tfa_29', dob='2008-09-01'):
    # Mimic the observed schema using only fictional field values.
    head = [f'Field {i}' for i in range(36)]
    for i, label in {0:'First Name:', 1:'Last Name:', 10:'Date of Birth:',
                     16:'Number of Volunteers in Group:', 17:EXPERIENCE,
                     20:'Form Name', 33:'Response Id', 35:'Ip Address'}.items():
        head[i] = label
    row = [''] * 42
    for i, value in {0:'Fictional', 1:'Person', 10:dob, 17:alias, 18:'tfa_59',
                     23:'Yes', 26:'Y2Y Harvard Square Weekly Volunteer Application', 39:'123'}.items():
        row[i] = value
    if appended:
        head += list(PREFERENCE_HEADERS) + ['Other question']
        row += [''] * 7
    return [ ['Export "Example" as of Wed Dec 30 2026'],
             ['https://help.formassembly.com/help/export'], head, row ]


class FormAssemblyTests(unittest.TestCase):
    def read(self, rows, **kwargs):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'export.csv'
            with p.open('w', encoding='utf-8', newline='') as f:
                csv.writer(f).writerows(rows)
            return read_volunteers(p, 'ignored', CONFIG, as_of=CUTOFF, **kwargs)

    def test_legacy_missing_headers(self):
        person, = self.read(legacy_rows(False), allow_inferred_aliases=True)
        self.assertEqual(person.preferences, {'Monday Breakfast':1, 'Monday Dinner':2})
        self.assertEqual(person.experience, 'returning')
        self.assertEqual(person.age_status, 'adult')

    def test_legacy_appended_headers(self):
        self.assertEqual(self.read(legacy_rows(), allow_inferred_aliases=True),
                         self.read(legacy_rows(False), allow_inferred_aliases=True))

    def test_requires_explicit_draft_opt_in(self):
        with self.assertRaisesRegex(ValueError, 'inferred, not verified'):
            self.read(legacy_rows())

    def test_verified_screenshot_aliases(self):
        rows = legacy_rows(alias='tfa_548')
        rows[-1][18] = 'tfa_578'
        person, = self.read(rows)
        self.assertEqual(person.preferences, {'Monday Breakfast':1, 'Monday Dinner':2})
        self.assertFalse(any(n.startswith('Inferred alias') for n in person.notes))

    def test_all_current_choice_ids_verified(self):
        aliases = load_aliases()
        shifts = [f'{day} {shift}' for day in
                  ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
                  for shift in ('Breakfast', 'Dinner', 'Evening', 'Overnight')]
        for rank, first_id in enumerate((548, 577, 607, 636, 666, 695), 1):
            for offset, shift in enumerate(shifts):
                with self.subTest(rank=rank, shift=shift):
                    self.assertEqual(aliases[rank, f'tfa_{first_id + offset}'],
                                     {'shift': shift, 'verified': True})
        self.assertFalse(aliases[1, 'tfa_29']['verified'])

    def test_current_export_readable_and_encoded_equivalent(self):
        # A current revision export has correctly aligned, labeled columns.
        header = ['First Name:', 'Last Name:', 'Date of Birth:', EXPERIENCE,
                  *PREFERENCE_HEADERS]
        meta = [['Export "Example" as of Wed Dec 30 2026'],
                ['https://help.formassembly.com/help/export']]
        prefix = ['Fictional', 'Person', '2000-01-01', 'No']
        readable = ['Monday Breakfast', 'Monday Dinner', 'Monday Evening', '', '', '']
        encoded = ['tfa_548', 'tfa_578', 'tfa_609', '', '', '']
        self.assertEqual(self.read(meta + [header, prefix + readable]),
                         self.read(meta + [header, prefix + encoded]))

    def test_wrong_rank_or_unknown_alias_fails_closed(self):
        for alias in ('tfa_577', 'tfa_99999'):
            with self.subTest(alias=alias), self.assertRaisesRegex(ValueError, 'has no mapping'):
                self.read(legacy_rows(alias=alias), allow_inferred_aliases=True)

    def test_bad_alignment_rejected(self):
        rows = legacy_rows()
        rows[-1][42] = 'unexpected populated placeholder'
        with self.assertRaisesRegex(ValueError, 'legacy row layout'):
            self.read(rows, allow_inferred_aliases=True)

    def test_age_still_enforced_after_repair(self):
        people = self.read(legacy_rows(dob='2008-09-02'), allow_inferred_aliases=True)
        self.assertEqual(people[0].age_status, 'minor')
        self.assertEqual(optimize(people, CONFIG), {})


if __name__ == '__main__':
    unittest.main()
