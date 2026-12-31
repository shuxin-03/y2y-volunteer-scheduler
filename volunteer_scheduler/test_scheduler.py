import unittest
from functools import partial
from scheduler import Volunteer as Applicant, optimize

# Synthetic participants in these non-age tests are known adults.
Volunteer = partial(Applicant, age_status="adult")


class SchedulingTests(unittest.TestCase):
    def test_global_assignment_beats_greedy(self):
        config = {'A':{'capacity':1}, 'B':{'capacity':1}}
        volunteers = [Volunteer(2,'Alex',{'A':1,'B':2},[]), Volunteer(3,'Jamie',{'A':1},[])]
        self.assertEqual(optimize(volunteers,config),{2:'B',3:'A'})

    def test_no_unlisted_assignment(self):
        config = {'A':{'capacity':0},'B':{'capacity':1}}
        self.assertEqual(optimize([Volunteer(2,'Alex',{'A':1},[])],config),{})

    def test_reservations(self):
        config = {'A':{'capacity':2,'reserved':1}}
        volunteers = [Volunteer(i,str(i),{'A':1},[]) for i in (2,3)]
        self.assertEqual(len(optimize(volunteers,config)),1)

    def test_no_preferences_or_duplicates(self):
        config = {'A':{'capacity':2}}
        volunteers = [Volunteer(2,'Alex',{},[]),Volunteer(3,'Jamie',{'A':1},['Duplicate name; verify identity before assigning'])]
        self.assertEqual(optimize(volunteers,config),{})

    def test_best_rank(self):
        config = {'A':{'capacity':1},'B':{'capacity':1}}
        volunteers = [Volunteer(2,'Alex',{'A':1,'B':2},[]),Volunteer(3,'Jamie',{'A':2,'B':1},[])]
        self.assertEqual(optimize(volunteers,config),{2:'A',3:'B'})

if __name__ == '__main__':
    unittest.main()
