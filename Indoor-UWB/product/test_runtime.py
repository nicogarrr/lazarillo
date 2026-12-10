"""Unified product, timers, authorization and HTTP integration, simulated only."""
import json,sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
HERE=Path(__file__).resolve().parent
for p in (HERE,HERE.parent/'service',HERE.parent/'security'):sys.path.insert(0,str(p))
# ID de esquema: unica fuente de verdad en contracts/.
sys.path.insert(0,str(HERE.parents[1]/'contracts'))
from identifiers import SCHEMA_SERVICE
from lazarillo import Product
from _test_fixture import product_config
from service import LiveService,ServiceCore
from operator_http import OperatorHTTP
from auth import hash_token
class Integration(unittest.TestCase):
 def setUp(self):
  self.cfg,path=product_config();self.base=path.resolve().parent
  self.p=Product(self.cfg,self.base)
 def env(self,t,seq=0):return dict(received_s=t,frame_id=self.cfg['frame_id'],topic='uwb/tag/7/status',payload=dict(tag_id=7,boot_id=1,seq=seq,units='m',fix_valid=True,fix_age_ms=10,z_clamped=False,position=dict(x=2,y=2,z=1)))
 def test_timer_creates_simulated_data_alert_without_telemetry(self):
  c=ServiceCore(self.p,{'no_data_s':5});c.handle_mqtt(self.env(0),0);c.on_tick(6)
  self.assertEqual(self.p.alerts.abiertas()[0]['regla'],'datos')
  self.assertIsNone(self.p.snapshot(16)['zones'][0]['occupied'])
  c.handle_mqtt(self.env(17,1),17);self.assertEqual(self.p.alerts.abiertas(),[])
 def test_real_elder_events_reach_alert_policy(self):
  self.p.step(self.env(0))
  # Rule thresholds configurable in the actual monitor; no fake input event.
  m=self.p.elders[(7,1)];m.still_s=4000
  self.p.step(self.env(1,1))
  self.assertTrue(self.p.alerts.abiertas())
  self.assertTrue(all(x['canal']=='sim_queue' for x in self.p.alerts.canal.mensajes))
 def test_ticks_escalate_and_ack_stops_escalation(self):
  from service import replay_session
  self.p.data_event(7,'aviso',0)
  self.p.tick(901)
  self.assertEqual(self.p.alerts.canal.mensajes[-1]['accion'],'escalar')
  aid=self.p.alerts.abiertas()[0]['id']
  self.assertTrue(self.p.alerts.ack(aid,902,'operator'))
  self.p.tick(1802)
  self.assertIsNotNone(self.p.alerts.abiertas()[0]['ack'])
 def test_tick_cannot_overtake_queued_input(self):
  svc=LiveService(self.p,{'schema':SCHEMA_SERVICE},clock=lambda:20,wall_clock=lambda:20)
  svc.transport.q.put((1,1.0,'mqtt','uwb/tag/7/status',self.env(1)['payload'],False))
  svc._do_tick()
  self.assertIsNone(self.p.alerts._t)
  svc._do_entry(svc.transport.q.get_nowait())
  svc._do_tick()
  self.assertEqual(self.p.alerts._t,20)
 def test_http_auth_permissions_and_dynamic_snapshot(self):
  token='test-runtime-token-000001';device='test-device-token-000002';operator='test-operator-token-000003'
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'hashes';path.write_text('reader:lectura:'+hash_token(token)+'\ndevice:dispositivo:'+hash_token(device)+'\noperator:operador:'+hash_token(operator)+'\n');path.chmod(0o600)
   svc=LiveService(self.p,{'schema':SCHEMA_SERVICE},clock=lambda:16)
   svc.core.handle_mqtt(self.env(0),0)
   http=OperatorHTTP(svc,path);http.start();base='http://127.0.0.1:'+str(http.server.server_port)
   def request(route,key=None,data=None):
    return urllib.request.urlopen(urllib.request.Request(base+route,headers={'Authorization':'Bearer '+key} if key else {},data=data),timeout=3)
   try:
    for route,key,code in [('/health',None,401),('/snapshot.json',device,403)]:
     with self.assertRaises(urllib.error.HTTPError) as e:request(route,key)
     self.assertEqual(e.exception.code,code)
    snap=json.load(request('/demo_snapshot.json',token));self.assertEqual(snap['tags'][0]['health'],'SIN_DATOS');self.assertIsNone(snap['zones'][0]['occupied'])
    with self.assertRaises(urllib.error.HTTPError) as e:request('/ack',token,b'{"alerta_id":"A-1"}')
    self.assertEqual(e.exception.code,403)
    self.assertIn(b'Lazarillo',request('/',token).read())
    self.p.data_event(7,'aviso',0)
    aid=self.p.alerts.abiertas()[0]['id']
    rec=Path(d)/'session.jsonl';svc._record=rec.open('w')
    response=json.load(request('/ack',operator,json.dumps({'alerta_id':aid}).encode()))
    self.assertTrue(response['acknowledged']);svc._record.close();svc._record=None
    line=json.loads(rec.read_text());self.assertEqual(line['kind'],'ack')
    from service import replay_session
    p2=Product(self.cfg,self.base);p2.data_event(7,'aviso',0)
    replay_session(p2,{'schema':SCHEMA_SERVICE},rec)
    self.assertEqual(p2.alerts.abiertas()[0]['ack'],self.p.alerts.abiertas()[0]['ack'])
   finally:http.stop()
if __name__=='__main__':unittest.main()
