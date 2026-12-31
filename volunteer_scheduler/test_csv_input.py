"""Regression tests for CSV parsing and unchanged scheduling/eligibility policy."""
import csv
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook
from scheduler import read_volunteers, optimize, write_schedule

AS_OF = date(2026, 9, 1)
CONFIG = {'Monday Breakfast': {'capacity': 1}}
SHEET = 'Contact(FormAssembly)'
HEADERS = ['First Name:', 'Last Name:'] + [
    f'{rank} preference availability:' for rank in
    ('First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth')
] + ['Date of Birth:', 'Have you ever been a weekly volunteer at Y2Y before?',
     'Volunteer Type', 'Assigned Shift']


def applicant(name, dob, role='', legacy='', experience='No', last='Example'):
    return [name, last, 'Monday Breakfast', '', '', '', '', '', dob,
            experience, role, legacy]


def save_csv(path, rows, encoding='utf-8'):
    with path.open('w', encoding=encoding, newline='') as handle:
        csv.writer(handle).writerows(rows)


class CSVInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def read(self, rows, name='Arbitrary filename.CSV', encoding='utf-8', historical=False):
        path = self.root / name
        save_csv(path, rows, encoding)
        return read_volunteers(path, 'Ignored for CSV', CONFIG, historical, as_of=AS_OF)

    def test_formassembly_preamble(self):
        people = self.read([['Export "Example" as of Wed Dec 30 2026'],
                            ["Here's how you can select which data gets exported: https://help.formassembly.com/help/export"],
                            HEADERS, applicant('Adult', '2000-01-01')])
        self.assertEqual(people[0].row, 4)
        self.assertEqual(people[0].preferences, {'Monday Breakfast': 1})

    def test_formassembly_missing_preference_headers(self):
        with self.assertRaisesRegex(ValueError, 'missing ranked preference headers'):
            self.read([['Export "Example" as of Wed Dec 30 2026'],
                       ['https://help.formassembly.com/help/export'],
                       ['First Name:', 'Last Name:', 'Date of Birth:']])

    def test_encoded_choice_rejected(self):
        row = applicant('Adult', '2000-01-01')
        row[2] = 'tfa_30'
        with self.assertRaisesRegex(ValueError, 'encoded FormAssembly choice'):
            self.read([HEADERS, row])

    def test_arbitrary_filename_bom_unicode_and_quoting(self):
        people = self.read([HEADERS, applicant('Ren\u00e9e', '2000-05-01', last='Doe, Jr.')],
                           encoding='utf-8-sig')
        self.assertEqual(people[0].name, 'Ren\u00e9e Doe, Jr.')
        self.assertEqual(people[0].age_status, 'adult')

    def test_csv_date_formats_and_birthday_boundary(self):
        dates = ['2008-09-01', '9/1/2008', '2008-09-01 00:00:00',
                 '2008-09-01T00:00:00', '09/01/2008 00:00:00',
                 '09/01/2008 12:00:00 AM', '09/01/2008 12:00 AM',
                 '2008-09-02', '9/2/2008']
        people = self.read([HEADERS] + [applicant(f'Person{i}', d) for i,d in enumerate(dates)])
        self.assertEqual([p.age_status for p in people], ['adult'] * 7 + ['minor'] * 2)

    def test_invalid_missing_ambiguous_and_future_birth_dates(self):
        dates = ['', 'invalid', '02/30/2000', '2030-01-01', '09/01/08', '39692', '31/12/2000']
        people = self.read([HEADERS] + [applicant(f'Person{i}', d) for i,d in enumerate(dates)])
        self.assertTrue(all(p.age_status == 'unknown' for p in people))
        self.assertEqual(optimize(people, CONFIG), {})

    def test_missing_birth_header_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'Date of Birth'):
            self.read([[h for h in HEADERS if h != 'Date of Birth:']])

    def test_duplicate_headers_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate column'):
            self.read([HEADERS + [' date of birth: ']])

    def test_empty_input_rejected(self):
        with self.assertRaisesRegex(ValueError, 'header row'):
            self.read([])

    def test_malformed_csv_rejected(self):
        p = self.root / 'broken.csv'
        p.write_text(','.join(HEADERS) + '\n"unclosed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Invalid CSV'):
            read_volunteers(p, SHEET, CONFIG, as_of=AS_OF)

    def test_extra_unlabelled_values_rejected(self):
        with self.assertRaisesRegex(ValueError, 'beyond the header'):
            self.read([HEADERS, applicant('Example', '2000-01-01') + ['extra']])

    def test_unsupported_extension_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported input format'):
            read_volunteers(self.root / 'data.txt', SHEET, CONFIG, as_of=AS_OF)

    def test_csv_and_xlsx_equivalence(self):
        rows = [HEADERS, applicant('Returning', '2000-01-01', experience='Yes'),
                applicant('New', '2000-01-02'), applicant('Minor', '2009-01-01'),
                applicant('Sub', '2000-01-01', role='Substitute')]
        csv_people = self.read(rows)
        p = self.root / 'Different workbook.xlsx'
        w = Workbook()
        s = w.active
        s.title = SHEET
        for row in rows:
            s.append(row)
        s.cell(2, 9, datetime(2000, 1, 1))
        w.save(p)
        w.close()
        xlsx_people = read_volunteers(p, SHEET, CONFIG, as_of=AS_OF)
        self.assertEqual(csv_people, xlsx_people)
        self.assertEqual(optimize(csv_people, CONFIG), optimize(xlsx_people, CONFIG))

    def test_age_filter_protects_all_rosters_and_preserves_waitlist(self):
        people = self.read([HEADERS,
            applicant('Adult', '2000-01-01', experience='Yes'),
            applicant('Waitlisted', '2000-01-01'),
            applicant('MinorWeekly', '2009-01-01'),
            applicant('MinorSub', '2009-01-01', role='Substitute'),
            applicant('MinorLegacy', '2009-01-01', legacy='Substitute'),
            applicant('UnknownSub', '', role='Substitute'),
            applicant('AdultSub', '2000-01-01', role='Substitute'),
            applicant('AdultLegacy', '2000-01-01', legacy='Substitute')], historical=True)
        assignments = optimize(people, CONFIG)
        self.assertEqual(assignments, {2: 'Monday Breakfast'})
        output = self.root / 'schedule.xlsx'
        counts = write_schedule(output, people, CONFIG, assignments, as_of=AS_OF)
        self.assertEqual(counts['Ineligible - under 18'], 3)
        self.assertEqual(counts['Age verification required'], 1)
        self.assertEqual(counts['Waitlisted'], 1)
        w = load_workbook(output, read_only=True, data_only=True)
        try:
            self.assertEqual([r[0] for r in list(w['Waitlist'].values)[1:]], [3])
            self.assertEqual([r[0] for r in list(w['Substitute Roster'].values)[1:]], [8, 9])
            self.assertEqual([r[0] for r in list(w['Age Eligibility Review'].values)[1:]], [4, 5, 6, 7])
        finally:
            w.close()


if __name__ == '__main__':
    unittest.main()
