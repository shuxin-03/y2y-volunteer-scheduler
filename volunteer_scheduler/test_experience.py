import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import Workbook, load_workbook
from functools import partial
from scheduler import Volunteer as Applicant, optimize, read_volunteers, read_config, write_schedule

# Synthetic participants in these non-age tests are known adults.
Volunteer = partial(Applicant, age_status="adult")


class ExperienceTests(unittest.TestCase):
    def test_returning_priority(self):
        c={'A':{'capacity':1}}
        vs=[Volunteer(2,'New',{'A':1},experience='new'),Volunteer(3,'Returning',{'A':2},experience='returning')]
        self.assertEqual(optimize(vs,c,0),{3:'A'})
        self.assertEqual(optimize(vs,c,0,False),{2:'A'})
    def test_experience_distribution(self):
        c={'A':{'capacity':2},'B':{'capacity':2}}
        vs=[Volunteer(i,str(i),{'A':1,'B':2},experience='returning' if i<4 else 'new') for i in range(2,6)]
        a=optimize(vs,c)
        self.assertEqual(len(a),4)
        self.assertEqual({a[2],a[3]},{'A','B'})
    def test_soft_target_and_unknown(self):
        c={'A':{'capacity':2},'B':{'capacity':1}}
        vs=[Volunteer(2,'A',{'A':1},experience='unknown'),Volunteer(3,'B',{'B':1},experience='new')]
        self.assertEqual(optimize(vs,c,2),{2:'A',3:'B'})
    def test_coverage_before_return_priority(self):
        c={'A':{'capacity':1},'B':{'capacity':1}}
        vs=[Volunteer(2,'Returning',{'A':1,'B':2},experience='returning'),Volunteer(3,'New',{'A':1},experience='new')]
        self.assertEqual(optimize(vs,c),{2:'B',3:'A'})
    def test_substitute_exclusion(self):
        c={'A':{'capacity':1}}
        vs=[Volunteer(2,'Sub',{'A':1},experience='returning',role='substitute'),Volunteer(3,'Weekly',{'A':1},experience='new')]
        self.assertEqual(optimize(vs,c),{3:'A'})
    def test_partner_capacity(self):
        c={'A':{'capacity':2,'partners':{'HMS':1}}}
        vs=[Volunteer(2,'A',{'A':1}),Volunteer(3,'B',{'A':1})]
        self.assertEqual(len(optimize(vs,c)),1)
    def test_import_roles_and_experience(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'test.xlsx'
            w=Workbook()
            s=w.active
            s.title='Contact(FormAssembly)'
            s.append(['First Name:','Last Name:']+[f'{r} preference availability:' for r in ['First','Second','Third','Fourth','Fifth','Sixth']]+['Have you ever been a weekly volunteer at Y2Y before?','Volunteer Type','Assigned Shift','Date of Birth:'])
            s.append(['Alex','A','A',None,None,None,None,None,' YES ',None,'Substitute','2000-01-01'])
            s.append(['Jamie','B','A',None,None,None,None,None,None,'Substitute',None,'2000-01-01'])
            s.append(['Sam','C','A',None,None,None,None,None,'No','Weekly',None,'2000-01-01'])
            w.save(p)
            c={'A':{'capacity':2}}
            v=read_volunteers(p,s.title,c)
            self.assertEqual([(x.experience,x.role) for x in v],[('returning','weekly'),('unknown','substitute'),('new','weekly')])
            v=read_volunteers(p,s.title,c,True)
            self.assertEqual(v[0].role,'substitute')
            self.assertEqual(optimize(v,c),{4:'A'})
            out=Path(d)/'out.xlsx'
            write_schedule(out,v,c,{4:'A'})
            wo=load_workbook(out,data_only=True)
            self.assertEqual(wo['Substitute Roster'].max_row,3)
            wo.close()
    def test_partner_config_validation(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'test.json'
            p.write_text('{"A":{"capacity":1,"partners":{"HMS":2}}}')
            with self.assertRaises(ValueError): read_config(p)

if __name__=='__main__': unittest.main()
