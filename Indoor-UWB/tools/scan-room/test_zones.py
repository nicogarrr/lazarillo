import json,unittest
from pathlib import Path
from zones import Monitor,validate,zone_at,inside,finite
class Tests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parent / 'fixtures' / 'home.json'
        with fixture.open(encoding='utf-8') as f:self.plan=json.load(f)
    def test_zone(self):self.assertEqual(Monitor(self.plan).step(0,2,2)['zone'],'salon')
    def test_boundary(self):self.assertEqual(Monitor(self.plan).step(0,4,2)['zone'],'UNKNOWN')
    def test_outside(self):self.assertEqual(Monitor(self.plan).step(0,20,2)['zone'],'UNKNOWN')
    def test_stale(self):self.assertIsNone(Monitor(self.plan).step(0,2,2,age_ms=501)['position_m'])
    def test_no_fix(self):self.assertEqual(Monitor(self.plan).step(0,2,2,fix_valid=False)['zone'],'UNKNOWN')
    def test_immobility(self):
        m=Monitor(self.plan,immobile_s=4)
        for t in range(5):r=m.step(t,2,2)
        self.assertTrue(r['immobility_indicator']);self.assertEqual(r['fall'],'NOT_INFERRED')
    def test_gap_resets(self):
        m=Monitor(self.plan,immobile_s=4);m.step(0,2,2);r=m.step(100,2,2)
        self.assertEqual(r['dwell_s'],0);self.assertFalse(r['immobility_indicator'])
    def test_motion_resets(self):
        m=Monitor(self.plan,immobile_s=2);m.step(0,2,2);m.step(1,2,2);r=m.step(2,3,2)
        self.assertFalse(r['immobility_indicator'])
    def test_overlap_unknown(self):
        self.plan['zones'].append({'id':'overlap','polygon':[[1,1],[3,1],[3,3],[1,3]]})
        self.assertEqual(Monitor(self.plan).step(0,2,2)['zone'],'UNKNOWN')

    def test_adaptador_geometria_unica(self):
        # zones.py ya no duplica point-in-polygon: re-exporta de zones_plan.
        self.plan['zones'].append({'id':'cama','priority':1,
                                   'polygon':[[1,1],[3,1],[3,3],[1,3]]})
        validate(self.plan)
        self.assertTrue(inside((2,2),self.plan['zones'][-1]['polygon']))
        self.assertTrue(finite(2.5))
        # Monitor sigue siendo estricto (unique): ignora priority.
        self.assertEqual(Monitor(self.plan).step(0,2,2)['zone'],'UNKNOWN')
        self.assertEqual(zone_at(self.plan,2,2,policy='unique'),None)
        self.assertEqual(zone_at(self.plan,2,2,policy='priority'),'cama')
    def test_clock_reject(self):
        m=Monitor(self.plan);m.step(1,2,2)
        with self.assertRaises(ValueError):m.step(1,2,2)
    def test_nan(self):self.assertEqual(Monitor(self.plan).step(0,float('nan'),2)['zone'],'UNKNOWN')
    def test_self_intersection(self):
        self.plan['zones'][0]['polygon']=[[0,0],[4,4],[0,3],[4,0]]
        with self.assertRaises(ValueError):validate(self.plan)
    def test_bad_limit(self):
        with self.assertRaises(ValueError):Monitor(self.plan,immobile_s=-1)
    def test_court(self):
        with (Path(__file__).resolve().parent / 'fixtures' / 'court.json').open(encoding='utf-8') as f:p=json.load(f)
        self.assertTrue(Monitor(p).step(0,10,5)['sport_position_valid'])
if __name__=='__main__':unittest.main()
