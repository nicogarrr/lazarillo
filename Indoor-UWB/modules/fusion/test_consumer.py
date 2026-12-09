import unittest,copy,os
from consumer import Consumer
class Test(unittest.TestCase):
 def setUp(self):
  self.c=Consumer({'0':[0,0,0],'1':[4,0,0],'2':[0,4,0],'3':[0,0,3]},os.environ['LAZARILLO_SOLVER'],{'n1':'room'},frame_id='test-frame')
  self.d=dict(tag_id=7,boot_id=3,seq=1,units='m',fix_valid=True,fix_age_ms=20,z_clamped=False,position=dict(x=2,y=2,z=1))
 def test_firmware_schema_uwb_only(self):
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertFalse(r['refined']);self.assertEqual(r['csi'],{})
 def test_csi_separate_advisory_stale(self):
  self.c.ingest('lazarillo/csi/n1/activity',dict(boot_id=1,seq=1,active=True),90)
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['csi']['n1']['active']);self.assertEqual(r['csi_person_association'],'UNKNOWN')
  self.d['seq']=2;r=self.c.ingest('uwb/tag/7/status',self.d,2000);self.assertEqual(r['csi'],{})
 def test_actual_rust_ipc(self):
  import math
  self.d.update(evidence='SIMULATED',experiment_ranges=[dict(anchor_id=i,range_m=math.dist([2,2,1],a),uncertainty_m=.1,quality=1)for i,a in enumerate(self.c.anchors.values())])
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['refined']);self.assertEqual(r['position_m'],[2,2,1])
 def test_bad_inputs(self):
  for k,v in [('units','cm'),('tag_id',8),('fix_valid',False),('fix_age_ms',1001),('z_clamped',True)]:
   d=copy.deepcopy(self.d);d[k]=v
   with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',d,100)
 def test_reorder_nan_missing(self):
  self.c.ingest('uwb/tag/7/status',self.d,100)
  with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',self.d,101)
  self.d['seq']=2;self.d['position']['z']=None
  with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',self.d,102)
 def test_actual_udp_wire(self):
  import struct
  packet=struct.pack('<IBBH IbB2sffII',0xC5110002,1,1,1200,700000,-50,1,b'\x00\x00',.1,3.,100,0)
  self.c.zone_nodes['1']='room'
  self.c.ingest_udp(packet,'127.0.0.1',{'1':'127.0.0.1'},90)
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['csi']['1']['active'])
  with self.assertRaises(ValueError):self.c.ingest_udp(packet,'127.0.0.1',{'1':'127.0.0.1'},95)
  with self.assertRaises(ValueError):self.c.ingest_udp(packet,'other',{'1':'127.0.0.1'},95)
  with self.assertRaises(ValueError):self.c.ingest_udp(packet[:-1],'127.0.0.1',{'1':'127.0.0.1'},95)
if __name__=='__main__':unittest.main()
