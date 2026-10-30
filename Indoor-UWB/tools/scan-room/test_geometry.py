import unittest,tempfile,json
from pathlib import Path
from geometry import crossings,load_walls
class Tests(unittest.TestCase):
    def test_cross(self):self.assertEqual(crossings([0,1],[2,1],[[[1,0],[1,2]]]),1)
    def test_door(self):self.assertEqual(crossings([0,1],[2,1],[[[1,0],[1,.8]],[[1,1.2],[1,2]]]),0)
    def test_tangent(self):self.assertEqual(crossings([0,0],[2,0],[[[1,0],[1,2]]]),0)
    def test_invalid(self):
        for walls in [[[[0,0],[0,0]]],[[[0,0],[float('nan'),2]]],[[[0,0],[True,2]]],None]:
            with tempfile.TemporaryDirectory() as t:
                p=Path(t)/'r.json';p.write_text(json.dumps(dict(version=1,units='m',walls=walls)))
                with self.assertRaises(ValueError):load_walls(p)
if __name__=='__main__':unittest.main()
