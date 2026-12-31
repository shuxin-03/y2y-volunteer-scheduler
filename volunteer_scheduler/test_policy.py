"""Regression tests for the clarified Y2Y scheduling policies."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from functools import partial
from scheduler import Volunteer as Applicant, optimize, read_config, write_schedule

# Synthetic participants in these non-age tests are known adults.
Volunteer = partial(Applicant, age_status="adult")



class PolicyTests(unittest.TestCase):
    def test_breakfast_dinner_before_evening_and_overnight(self):
        config = {
            'Breakfast': {'capacity': 2, 'experience_target': 2, 'experience_priority': 1},
            'Evening': {'capacity': 1, 'experience_target': 1, 'experience_priority': 2},
            'Overnight': {'capacity': 1, 'experience_target': 1, 'experience_priority': 3},
        }
        volunteers = [
            Volunteer(2, 'R1', {'Evening': 1, 'Breakfast': 2}, experience='returning'),
            Volunteer(3, 'R2', {'Overnight': 1, 'Breakfast': 2}, experience='returning'),
            Volunteer(4, 'N1', {'Breakfast': 1, 'Evening': 2}, experience='new'),
            Volunteer(5, 'N2', {'Breakfast': 1, 'Overnight': 2}, experience='new'),
        ]
        self.assertEqual(optimize(volunteers, config),
                         {2: 'Breakfast', 3: 'Breakfast', 4: 'Evening', 5: 'Overnight'})

    def test_evening_before_overnight(self):
        config = {'Evening': {'capacity': 1, 'experience_priority': 2},
                  'Overnight': {'capacity': 1, 'experience_priority': 3}}
        volunteers = [Volunteer(2, 'R', {'Overnight': 1, 'Evening': 2}, experience='returning'),
                      Volunteer(3, 'N', {'Evening': 1, 'Overnight': 2}, experience='new')]
        self.assertEqual(optimize(volunteers, config), {2: 'Evening', 3: 'Overnight'})

    def test_placements_before_experience(self):
        config = {'Breakfast': {'capacity': 1, 'experience_priority': 1},
                  'Evening': {'capacity': 1, 'experience_priority': 2}}
        volunteers = [Volunteer(2, 'R', {'Breakfast': 1, 'Evening': 2}, experience='returning'),
                      Volunteer(3, 'N', {'Breakfast': 1}, experience='new')]
        self.assertEqual(optimize(volunteers, config), {2: 'Evening', 3: 'Breakfast'})

    def test_exact_partner_configuration(self):
        config = read_config(Path(__file__).with_name('shifts.json'))
        reserved_4b = {s: r['partners']['4Boston'] for s,r in config.items()
                       if '4Boston' in r.get('partners', {})}
        self.assertEqual(reserved_4b, {f'{day} Evening': 3 for day in ('Monday','Tuesday','Wednesday')})
        for shift, rule in config.items():
            kind = shift.split()[-1]
            self.assertEqual(rule['experience_target'], 2 if kind in ('Breakfast','Dinner') else 1)
            self.assertEqual(rule['experience_priority'], {'Breakfast':1,'Dinner':1,'Evening':2,'Overnight':3}[kind])

    def test_partner_seats_do_not_count_as_experienced(self):
        config = {'Monday Evening': {'capacity': 4, 'partners': {'4Boston': 3}, 'experience_target': 1}}
        volunteers = [Volunteer(2, 'New', {'Monday Evening':1}, experience='new')]
        with TemporaryDirectory() as d:
            out = Path(d)/'schedule.xlsx'
            write_schedule(out, volunteers, config, optimize(volunteers, config))
            wb = load_workbook(out, data_only=True)
            row = list(wb['Coverage'].values)[1]
            self.assertEqual((row[2],row[3],row[5],row[7]), (3,1,0,1))
            wb.close()

    def test_waitlist_is_separate_from_requested_substitutes(self):
        config = {'A': {'capacity':1}}
        volunteers = [Volunteer(2,'R',{'A':1},experience='returning'),
                      Volunteer(3,'N',{'A':1},experience='new'),
                      Volunteer(4,'Missing availability',{}),
                      Volunteer(5,'Requested',{'A':1},role='substitute',role_source='Staff-recorded substitute request'),
                      Volunteer(6,'Historical',{},role='substitute',role_source='Historical substitute label (origin unverified)'),
                      Volunteer(7,'Duplicate',{'A':1},notes=['Duplicate name; verify identity before assigning'])]
        with TemporaryDirectory() as d:
            out = Path(d)/'schedule.xlsx'
            counts = write_schedule(out, volunteers, config, optimize(volunteers, config))
            self.assertEqual(dict(counts), {'Assigned':1,'Waitlisted':2,'Requested substitute':1,'Historical substitute - verify':1,'Manual review':1})
            wb = load_workbook(out, data_only=True)
            self.assertEqual({r[0] for r in list(wb['Waitlist'].values)[1:]}, {3,4})
            self.assertEqual({r[0] for r in list(wb['Substitute Roster'].values)[1:]}, {5,6})
            wb.close()

    def test_all_zero_capacity(self):
        self.assertEqual(optimize([Volunteer(2,'A',{'A':1})], {'A':{'capacity':0}}), {})


if __name__ == '__main__':
    unittest.main()
