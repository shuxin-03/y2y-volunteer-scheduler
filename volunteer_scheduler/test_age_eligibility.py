"""Tests for fail-closed age eligibility and all downstream rosters."""
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import Workbook, load_workbook
from scheduler import classify_age, read_volunteers, optimize, validate, write_schedule, Volunteer

AS_OF = date(2026, 9, 1)
CONFIG = {'A': {'capacity': 3}}

class AgeEligibilityTests(unittest.TestCase):
    def test_birthday_boundary(self):
        self.assertEqual(classify_age('2008-09-01', AS_OF), 'adult')
        self.assertEqual(classify_age('2008-09-02', AS_OF), 'minor')
        self.assertEqual(classify_age(datetime(2008,8,31), AS_OF), 'adult')

    def test_supported_dates_and_leap_day(self):
        self.assertEqual(classify_age('09/01/2008', AS_OF), 'adult')
        self.assertEqual(classify_age(date(2008,2,29), date(2026,2,28)), 'minor')
        self.assertEqual(classify_age(date(2008,2,29), date(2026,3,1)), 'adult')

    def test_missing_invalid_future_dates(self):
        for value in (None, '', 'unknown', '02/30/2000', '2030-01-01', 12345):
            with self.subTest(value=value):
                self.assertEqual(classify_age(value, AS_OF), 'unknown')

    def test_optimizer_and_validation_reject_unverified_ages(self):
        for age in ('minor', 'unknown'):
            v = Volunteer(2,'Applicant',{'A':1},experience='returning',age_status=age)
            self.assertEqual(optimize([v], CONFIG), {})
            with self.assertRaises(ValueError):
                validate([v], CONFIG, {2:'A'})

    def test_import_and_all_rosters(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'input.xlsx'
            w=Workbook()
            s=w.active
            s.title='Contact(FormAssembly)'
            s.append(['First Name:','Last Name:']+[f'{r} preference availability:' for r in ('First','Second','Third','Fourth','Fifth','Sixth')]+['Date of Birth:','Volunteer Type','Assigned Shift'])
            for name,dob,role,legacy in [('Adult','2008-09-01',None,None),('Minor','2008-09-02',None,None),('MinorSub','2009-01-01','Substitute',None),('Unknown',None,None,None),('UnknownSub','bad','Substitute',None),('MinorLegacy','2009-01-01',None,'Substitute'),('AdultSub','2000-01-01','Substitute',None)]:
                s.append([name,'Example','A',None,None,None,None,None,dob,role,legacy])
            w.save(p)
            volunteers=read_volunteers(p,s.title,CONFIG,True,as_of=AS_OF)
            assignments=optimize(volunteers,CONFIG)
            self.assertEqual(assignments,{2:'A'})
            out=Path(d)/'output.xlsx'
            counts=write_schedule(out,volunteers,CONFIG,assignments,as_of=AS_OF)
            self.assertEqual(counts['Ineligible - under 18'],3)
            self.assertEqual(counts['Age verification required'],2)
            with_workbook=load_workbook(out,data_only=True)
            try:
                self.assertEqual([r[0] for r in list(with_workbook['Substitute Roster'].values)[1:]],[8])
                self.assertEqual(with_workbook['Waitlist'].max_row,1)
                self.assertEqual(with_workbook['Age Eligibility Review'].max_row,6)
                self.assertNotIn('2008-09-01',str(list(with_workbook['Assignment Review'].values)))
            finally:
                with_workbook.close()

    def test_missing_birth_date_column_fails_closed(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'input.xlsx'
            w=Workbook()
            s=w.active
            s.append(['First Name:','Last Name:']+[f'{r} preference availability:' for r in ('First','Second','Third','Fourth','Fifth','Sixth')])
            w.save(p)
            with self.assertRaisesRegex(ValueError,'Date of Birth'):
                read_volunteers(p,s.title,CONFIG,as_of=AS_OF)

if __name__ == '__main__':
    unittest.main()
