import unittest,json
from pathlib import Path
from lazarillo import Product
class Test(unittest.TestCase):
 def setUp(self):self.c=json.loads((Path(__file__).parent/'config.sim.json').read_text());self.p=Product(self.c)
 def env(self,t=20):return dict(received_s=t,frame_id=self.c['frame_id'],topic='uwb/tag/7/status',payload=dict(tag_id=7,boot_id=1,seq=1,units='m',fix_valid=True,fix_age_ms=10,z_clamped=False,position=dict(x=2,y=2,z=1)))
 def test_chain_actual_modules(self):
  r=self.p.step(self.env());self.assertEqual(r['external_notifications'],'NONE');self.assertTrue(r['ha_simulated_messages']);self.assertEqual(r['zone'],'salon');self.assertFalse(r['baseline_experiment']['imu']['enabled']);self.assertEqual(r['position']['mode'],'UWB_ONLY_CSI_ADVISORY')
 def test_stale_never_reaches_rules(self):
  e=self.env();e['payload']['fix_age_ms']=600
  with self.assertRaises(ValueError):self.p.step(e)
  self.assertEqual(self.p.elders,{})
 def test_frame_retained_identity(self):
  for k,v in [('frame_id','other'),('retained',True)]:
   e=self.env();e[k]=v
   with self.assertRaises(ValueError):self.p.step(e)
 def test_reset_separates_state(self):
  self.p.step(self.env());e=self.env(21);e['payload']['boot_id']=2;self.p.step(e);self.assertEqual(len(self.p.elders),2)
 def test_no_live_side_effect_config(self):
  self.c['network']='ENABLED'
  with self.assertRaises(ValueError):Product(self.c)
if __name__=='__main__':unittest.main()
