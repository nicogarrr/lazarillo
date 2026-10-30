import unittest
import numpy as np
from csi_channel import _resolve_pkt_hz
class PacketRateTests(unittest.TestCase):
    def test_infers_rate(self):
        for hz in (10,20,50):self.assertEqual(_resolve_pkt_hz(np.arange(100)/hz,None),hz)
    def test_rejects_invalid_explicit_rate(self):
        for v in (0,-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):_resolve_pkt_hz(None,v)
    def test_fallback(self):self.assertEqual(_resolve_pkt_hz([],None),50)
if __name__=='__main__':unittest.main()
