import unittest,copy,os,struct
from consumer import Consumer
from csi_wire import (BREATHING_SCALE, HEARTRATE_SCALE, MAGIC, SIZE,
                      STRUCT_FORMAT, unpack_edge_vitals)
class Test(unittest.TestCase):
 def setUp(self):
  self.c=Consumer({'0':[0,0,0],'1':[4,0,0],'2':[0,4,0],'3':[0,0,3]},os.environ['LAZARILLO_SOLVER'],{'n1':'room'},frame_id='test-frame')
  self.d=dict(tag_id=7,boot_id=3,seq=1,units='m',fix_valid=True,fix_age_ms=20,z_clamped=False,position=dict(x=2,y=2,z=1))
 def test_firmware_schema_uwb_only(self):
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertFalse(r['refined']);self.assertEqual(r['csi'],{})
 def test_csi_separate_advisory_stale(self):
  self.c.ingest('lazarillo/csi/n1/activity',dict(boot_id=1,seq=1,active=True),90)
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['csi']['n1']['active']);self.assertEqual(r['csi_person_association'],'UNKNOWN')
  # CSI (~1 Hz) keeps its own 2 s window, independent from UWB max_age_ms.
  self.d['seq']=2;r=self.c.ingest('uwb/tag/7/status',self.d,2000);self.assertIn('n1',r['csi'])
  self.d['seq']=3;r=self.c.ingest('uwb/tag/7/status',self.d,2101);self.assertEqual(r['csi'],{})
 def test_actual_rust_ipc(self):
  import math
  self.d.update(evidence='SIMULATED',experiment_ranges=[dict(anchor_id=i,range_m=math.dist([2,2,1],a),uncertainty_m=.1,quality=1)for i,a in enumerate(self.c.anchors.values())])
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['refined']);self.assertEqual(r['position_m'],[2,2,1])
 def test_bad_inputs(self):
  for k,v in [('units','cm'),('tag_id',8),('fix_valid',False),('fix_age_ms',1001),('z_clamped','yes')]:
   d=copy.deepcopy(self.d);d[k]=v
   with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',d,100)
 def test_z_clamped_keeps_xy_marks_z_invalid(self):
  # z retenida por el floor fix NO invalida x/y: se acepta el fix, se marca
  # z_valid=false y jamas se usa esa z para altura/refinamiento.
  self.d.update(z_clamped=True,position=dict(x=2,y=2,z=9.0))
  r=self.c.ingest('uwb/tag/7/status',self.d,100)
  self.assertEqual(r['position_m'],[2,2,None])
  self.assertEqual(r['fix_valid'],True)
  self.assertEqual(r['z_clamped'],True)
  self.assertEqual(r['z_valid'],False)
  self.assertFalse(r['refined'])
  self.assertEqual(r['mode'],'UWB_ONLY_CSI_ADVISORY')
 def test_z_clamped_with_null_z_keeps_xy(self):
  self.d.update(z_clamped=True,position=dict(x=2,y=2,z=None))
  r=self.c.ingest('uwb/tag/7/status',self.d,100)
  self.assertEqual(r['position_m'],[2,2,None])
  self.assertFalse(r['z_valid'])
 def test_csi_uses_own_freshness_window(self):
  # UWB max_age_ms=1000 (default) no debe fijar la frescura CSI (~1 Hz).
  self.c.ingest('lazarillo/csi/n1/activity',dict(boot_id=1,seq=1,active=True),0)
  self.d['seq']=1;r=self.c.ingest('uwb/tag/7/status',self.d,1500)
  self.assertIn('n1',r['csi'])                 # 1.5 s < 2 s CSI
  self.d['seq']=2;r=self.c.ingest('uwb/tag/7/status',self.d,2101)
  self.assertEqual(r['csi'],{})                # 2.101 s > 2 s CSI
 def test_uwb_freshness_stays_at_max_age(self):
  self.d['fix_age_ms']=1001
  with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',self.d,100)
 def test_reorder_nan_missing(self):
  self.c.ingest('uwb/tag/7/status',self.d,100)
  with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',self.d,101)
  self.d['seq']=2;self.d['position']['z']=None
  with self.assertRaises(ValueError):self.c.ingest('uwb/tag/7/status',self.d,102)
 def _wire_packet(self,node=1,flags=1,br=1200,hr=700000,motion=.1,presence=3.):
  return struct.pack(STRUCT_FORMAT,MAGIC,node,flags,br,hr,-50,1,b'\x00\x00',motion,presence,100,0)

 def test_wire_module_valida_longitud_magic_flags_finitud(self):
  self.assertEqual(SIZE,struct.calcsize(STRUCT_FORMAT))
  v=unpack_edge_vitals(self._wire_packet())
  self.assertEqual(v.node,'1');self.assertEqual(v.flags,1);self.assertEqual(v.ts_ms,100)
  with self.assertRaises(ValueError):unpack_edge_vitals(self._wire_packet()[:-1])
  with self.assertRaises(ValueError):unpack_edge_vitals(b'\xff'*SIZE)
  fields=list(struct.unpack(STRUCT_FORMAT,self._wire_packet()))
  for idx,bad in [(2,8),(8,float('nan')),(9,float('inf'))]:  # flags, motion, presence
   f=fields[:];f[idx]=bad
   with self.assertRaises(ValueError):unpack_edge_vitals(struct.pack(STRUCT_FORMAT,*f))

 def test_observaciones_csi_semanticas(self):
  self.c.zone_nodes['1']='room'
  self.c.ingest_udp(self._wire_packet(flags=7),'127.0.0.1',{'1':'127.0.0.1'},90)
  obs=self.c.get_csi_observations()
  self.assertEqual(set(obs),{'1'})
  o=obs['1']
  self.assertEqual(o['schema'],'lazarillo/csi/observation/1')
  self.assertEqual(o['evidence_path'],'unknown')
  self.assertEqual(o['node_id'],1);self.assertEqual(o['room_id'],'room')
  self.assertTrue(o['presence']);self.assertTrue(o['fall']);self.assertTrue(o['motion'])
  self.assertIsNone(o['presence_confirmed'])
  self.assertEqual(o['breathing_bpm'],1200/BREATHING_SCALE)
  self.assertEqual(o['heartrate_bpm'],700000/HEARTRATE_SCALE)
  self.assertEqual(o['rssi_dbm'],-50);self.assertEqual(o['n_persons'],1)
  self.assertEqual(o['presence_score'],3.);self.assertAlmostEqual(o['motion_energy'],.1,places=6)
  self.assertEqual(o['ts_ms'],100)
  # Advisory: sin identidad de persona ni control de alarma.
  self.assertNotIn('person_id',o);self.assertNotIn('alarm',o)
  # La API publica devuelve copia: no expone el dict interno a mutacion.
  obs.clear();self.assertEqual(len(self.c.get_csi_observations()),1)

 def test_actual_udp_wire(self):
  packet=self._wire_packet()
  self.c.zone_nodes['1']='room'
  self.c.ingest_udp(packet,'127.0.0.1',{'1':'127.0.0.1'},90)
  r=self.c.ingest('uwb/tag/7/status',self.d,100);self.assertTrue(r['csi']['1']['active'])
  with self.assertRaises(ValueError):self.c.ingest_udp(packet,'127.0.0.1',{'1':'127.0.0.1'},95)
  with self.assertRaises(ValueError):self.c.ingest_udp(packet,'other',{'1':'127.0.0.1'},95)
  with self.assertRaises(ValueError):self.c.ingest_udp(packet[:-1],'127.0.0.1',{'1':'127.0.0.1'},95)
if __name__=='__main__':unittest.main()
