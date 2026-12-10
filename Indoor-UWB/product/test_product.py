import unittest,json
from pathlib import Path
from lazarillo import Product
from _test_fixture import product_config, make_product
class Test(unittest.TestCase):
 def setUp(self):
  self.c,self.cfg_path=product_config();self.p=Product(self.c,self.cfg_path.resolve().parent)
 def env(self,t=20,wall=None,seq=1):
  e=dict(received_s=t,frame_id=self.c['frame_id'],topic='uwb/tag/7/status',payload=dict(tag_id=7,boot_id=1,seq=seq,units='m',fix_valid=True,fix_age_ms=10,z_clamped=False,position=dict(x=2,y=2,z=1)))
  if wall is not None:e['wall_s']=wall
  return e
 def test_chain_actual_modules(self):
  r=self.p.step(self.env());self.assertEqual(r['external_notifications'],'NONE');self.assertTrue(r['ha_simulated_messages']);self.assertEqual(r['zone'],'salon');self.assertFalse(r['baseline_experiment']['imu']['enabled']);self.assertEqual(r['position']['mode'],'UWB_ONLY_CSI_ADVISORY')
  self.assertEqual(r['wall_s_source'],'RECEIVED_S_FALLBACK')  # entrada legacy sin wall_s
 def test_stale_never_reaches_rules(self):
  e=self.env();e['payload']['fix_age_ms']=600
  with self.assertRaises(ValueError):self.p.step(e)
  self.assertEqual(self.p.elders,{})
 def test_z_clamped_keeps_xy_but_never_uses_invalid_z(self):
  # z clamped: x/y siguen valiendo para zona/eldercare; la z retenida no
  # entra en latest (z=None), ni en el baseline UWB (que no actualiza con
  # z_clamped), ni en las reglas (que son 2D).
  e=self.env();e['payload'].update(z_clamped=True,position=dict(x=2,y=2,z=9.0))
  r=self.p.step(e)
  self.assertEqual(r['zone'],'salon')
  self.assertEqual(r['position']['z_valid'],False)
  self.assertEqual(r['position']['z_clamped'],True)
  self.assertEqual(r['position']['position_m'][:2],[2,2])
  self.assertIsNone(self.p.latest[7]['z'])
  self.assertEqual(r['eldercare']['state'],'OK')
  self.assertEqual(r['baseline_experiment']['state'],'normal')
 def test_csi_freshness_window_from_config(self):
  self.assertEqual(self.p.cfg.get('csi_max_age_ms'),2000)
  self.assertEqual(self.p.consumer.csi_max_age_ms,2000)
  self.assertEqual(self.p.consumer.max_age_ms,500)  # UWB sin cambios
 def test_elder_max_age_follows_config(self):
  # Consumer y ElderMonitor deben usar el MISMO max_age_ms validado: antes
  # el monitor tenia 500 cableado y pausaba la evidencia con configs mayores.
  self.c['max_age_ms']=1000
  p=Product(self.c,self.cfg_path.resolve().parent)
  e=self.env();e['payload']['fix_age_ms']=800
  r=p.step(e)
  self.assertEqual(p.elders[(7,1)].last_valid_t,20)
  self.assertEqual(r['eldercare']['state'],'OK')
 def test_frame_retained_identity(self):
  for k,v in [('frame_id','other'),('retained',True)]:
   e=self.env();e[k]=v
   with self.assertRaises(ValueError):self.p.step(e)
 def test_reset_separates_state(self):
  self.p.step(self.env());e=self.env(21);e['payload']['boot_id']=2;self.p.step(e);self.assertEqual(len(self.p.elders),2)
 def test_no_live_side_effect_config(self):
  self.c['network']='ENABLED'
  with self.assertRaises(ValueError):Product(self.c)
 def test_wall_s_epoch_used_for_night(self):
  # t=mediodia (si se usara como epoch) y wall_s=00:30 UTC: salon nocturno
  # (45 min vigilancia). 50 min quieto -> VIGILANCIA por wall_s, no por t.
  wall=1767313800.0
  for k in range(50):
   r=self.p.step(self.env(12*3600+k*60+1,wall=wall+k*60,seq=k))
  self.assertTrue(r['eldercare']['night'])
  self.assertEqual(r['eldercare']['state'],'VIGILANCIA')
  self.assertEqual(r['wall_s'],wall+49*60)
  self.assertEqual(r['wall_s_source'],'ENVELOPE')
 def test_udp_csi_updates_elder_hint_end_to_end(self):
  import struct
  def pkt(ts,flags):return struct.pack('<IBBH IbB2sffII',0xC5110002,1,flags,1200,0,-50,1,b'\0\0',.1,3.,ts,0)
  self.p.step(self.env(0,wall=1000000000.0,seq=0))    # elder en 'salon'
  self.p.ingest_udp(pkt(1000,0),'127.0.0.1',1)  # sin presencia -> vacia
  r=self.p.step(self.env(1.2,wall=1000000001.2,seq=1))
  self.assertTrue(r['eldercare']['csi_room_empty'])
  self.p.ingest_udp(pkt(1001,1),'127.0.0.1',3)  # presencia
  r=self.p.step(self.env(3.2,wall=1000000003.2,seq=2))
  self.assertFalse(r['eldercare']['csi_room_empty'])
 def test_csi_hint_reaches_alert_priority(self):
  import struct
  wall=1767268800.0
  pkt=struct.pack('<IBBH IbB2sffII',0xC5110002,1,0,1200,0,-50,1,b'\0\0',.1,3.,1000,0)
  self.p.step(self.env(0,wall=wall,seq=0))
  self.p.ingest_udp(pkt,'127.0.0.1',1)          # estancia vacia (sin presencia)
  self.p.elders[(7,1)].still_s=11000            # aviso inminente, sin fake event
  r=self.p.step(self.env(1.2,wall=wall+1.2,seq=1))
  self.assertEqual(r['eldercare']['state'],'AVISO')   # CSI no lo cierra
  self.assertTrue(r['eldercare']['csi_room_empty'])
  self.assertEqual(r['simulated_alert_messages'][0]['prioridad_csi'],'POR_VERIFICAR')
 def test_wall_s_invalid_rejected(self):
  for bad in (-1,True,float('nan')):
   e=self.env();e['wall_s']=bad
   with self.assertRaises(ValueError):self.p.step(e)
if __name__=='__main__':unittest.main()
