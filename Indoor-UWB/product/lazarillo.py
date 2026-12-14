#!/usr/bin/env python3
"""Single offline product integration entry. No sockets, no real notifications.
Input is recorded JSONL envelopes, never interpreted as owner instructions.
"""
import argparse,json,math,sys,warnings
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for p in [ROOT/'modules'/'fusion',ROOT/'mqtt',ROOT/'modules',ROOT/'eldercare',ROOT/'installer',ROOT/'alerts',ROOT/'product-ui'/'ha']:
    sys.path.insert(0,str(p))
# IDs de esquema y etiquetas de evidencia: unica fuente de verdad en contracts/.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'contracts'))
from identifiers import (SCHEMA_PRODUCT,SCHEMA_SERVICE,EVIDENCE_SIMULADO,
                         EVIDENCE_OFFLINE_REPLAY,EVIDENCE_OFFLINE_ADVISORY)
from installer import validate_config
from consumer import Consumer
from bridge import Bridge
from sim_broker import SimBroker
from rules import ElderMonitor
from policy import MotorAlertas
from snapshot import build_snapshot
from collections import deque
from imu.fusion_imu_uwb import FusionIMUUWB
from espectre.espectre_motion import EspectreMotion, PREFIX as ESPECTRE_PREFIX
class Product:
    def __init__(self,config,base=None):
        if config.get('schema')!=SCHEMA_PRODUCT or config.get('units')!='m' or config.get('network')!='DISABLED':raise ValueError('only validated offline meter config supported')
        if not isinstance(config.get('frame_id'),str) or not config['frame_id']:raise ValueError('frame required')
        if config.get('imu_enabled')is not False:raise ValueError('IMU experimental disabled in product entry')
        ok,reasons,warnings,report=validate_config(config,base or Path(__file__).parent)
        if not ok:raise ValueError('installer rejected configuration: '+'; '.join(reasons))
        self.cfg=config;self.base=base or Path(__file__).parent
        self.frames={};self.elders={};self.last_time={};self.clock=0.0;self.active_boot={};self.retired_boots=set()
        self._warned_wall=False
        solver=str((self.base/config['solver']).resolve())
        self.consumer=Consumer(config['anchors_m'],solver,config['zone_nodes'],config['max_age_ms'],
                               frame_id=config['frame_id'],
                               csi_max_age_ms=config.get('csi_max_age_ms',2000),
                               solver_timeout_s=config.get('solver_timeout_s',2.0))
        self.espectre = EspectreMotion(config.get('espectre_devices', {}),
                                      [z['id'] for z in config['plan']['zones']])
        self.alerts=MotorAlertas(config.get('alerts', {'recipients': {'cuidador_principal':['demo-primary'], 'contacto_secundario':['demo-secondary']}}))
        self.alerts.canal.mensajes=deque(maxlen=1000);self.alerts.historial=deque(maxlen=1000)
        self.latest={}
        self.broker=SimBroker();self.bridge=Bridge(config['plan'],clock=lambda:self.clock)
        self.bridge.attach(self.broker.connect('ha-simulation'))
    def step(self,envelope):
        t=envelope.get('received_s')
        if type(t) not in (int,float) or not math.isfinite(t) or t<0:raise ValueError('explicit finite replay receive time required')
        topic=envelope['topic']
        if isinstance(topic, str) and topic.startswith(ESPECTRE_PREFIX + '/'):
            if envelope.get('frame_id') != self.cfg['frame_id']:
                raise ValueError('wrong frame')
            # Solo replay de movimiento. No actualiza reloj UWB, ocupación,
            # historial, REST, alerta ni hint CSI de estancia vacía.
            if t >= 2**64 / 1000:
                raise ValueError('ESPectre: reloj de recepción fuera de rango')
            obs = self.espectre.ingest(topic, envelope['payload'],
                                      envelope.get('retained', False), int(t*1000))
            return {'evidence': EVIDENCE_OFFLINE_ADVISORY,
                    'accepted': 'ESPECTRE_AUXILIARY', 'observation': obs,
                    'alarm_control': 'NONE'}
        # Dos relojes: received_s ordena (monotono en vivo, replay en offline);
        # wall_s (epoch) es el UNICO valido para hora del dia y alertas.
        wall=envelope.get('wall_s')
        if wall is None:
            wall=t;wall_source='RECEIVED_S_FALLBACK'
            if not self._warned_wall:
                warnings.warn('envelope sin wall_s (epoch): se usa received_s para eldercare/alertas (fallback documentado)',RuntimeWarning,stacklevel=2)
                self._warned_wall=True
        else:
            if type(wall) not in (int,float) or not math.isfinite(wall) or wall<0:raise ValueError('wall_s epoch finito >= 0 requerido')
            wall_source='ENVELOPE'
        if envelope.get('frame_id')!=self.cfg['frame_id']:raise ValueError('wrong frame')
        topic=envelope['topic'];payload=envelope['payload']
        raw=json.loads(payload) if isinstance(payload,(str,bytes)) else payload
        if topic.startswith('uwb/tag/'):
            k=(raw.get('tag_id'),raw.get('boot_id'))
            if k in self.retired_boots:raise ValueError('retired boot replay')
        if envelope.get('retained',False):raise ValueError('retained receive age unverified')
        # Monotonic arrival ordering checked globally, not device uptime.
        if t<self.clock:raise ValueError('reordered replay receive time')
        self.clock=t
        result=self.consumer.ingest(topic,payload,int(t*1000))
        if result is None:return {'evidence':EVIDENCE_OFFLINE_ADVISORY,'accepted':'CSI_ADVISORY','alarm_control':'NONE'}
        tag=result['tag_id'];boot=result['boot_id'];key=(tag,boot)
        if tag in self.active_boot and self.active_boot[tag]!=boot:
            self.retired_boots.add((tag,self.active_boot[tag]))
        self.active_boot[tag]=boot
        if t<=self.last_time.get(key,-1):raise ValueError('nonincreasing tag receive time')
        self.last_time[key]=t
        # Separate per-boot state avoids carrying dwell/fall candidate across reset.
        if key not in self.elders:
            self.elders[key]=ElderMonitor(self.cfg['plan'],max_age_ms=self.cfg['max_age_ms'])
            self.frames[key]=FusionIMUUWB(enable_imu=False)
        d=json.loads(payload) if isinstance(payload,(str,bytes)) else dict(payload)
        # Only strict consumer-validated positions go to zones/rules. A
        # z_clamped fix keeps x/y but the stale z is never used downstream:
        # it becomes None for the baseline/rules (which are 2D/height-safe).
        p=result['position_m'];z_valid=result.get('z_valid',True)
        clean=dict(d,position=dict(x=p[0],y=p[1],z=p[2] if z_valid else None),
                   z_valid=z_valid,z_clamped=result.get('z_clamped',False))
        start=len(self.broker.messages)
        self.broker.connect('replay-input').publish(topic,json.dumps(clean))
        monitor=self.elders[key];ev_start=len(monitor.events)
        # CSI edge-vitals: hint de ESTANCIA VACIA para la zona actual del
        # elder. Solo prioriza; ElderMonitor nunca lo usa para cerrar/suprimir.
        monitor.update_csi_hint(self._zone_csi_hint(monitor.zone,t))
        elder=monitor.step(t,p[0],p[1],fix_valid=result['fix_valid'],age_ms=d['fix_age_ms'],wall_t=wall)
        # Primera muestra: la zona se acaba de descubrir; deja el hint listo.
        monitor.update_csi_hint(self._zone_csi_hint(monitor.zone,t))
        baseline=self.frames[key].update_uwb(clean,t)
        messages=[]
        for ev in monitor.events[ev_start:]:
            messages+=self.alerts.procesar(dict(ev,source='eldercare',tag=tag,evidence_t=wall,csi=monitor.csi_empty),wall)
        monitor.events.clear()
        messages+=self.alerts.procesar(dict(source='baseline_uwb',state=baseline['state'],tag=tag,evidence_t=wall),wall)
        messages+=self.alerts.tick(wall)
        self.latest[tag]={'id':tag,'zone':self.bridge.tag_zone.get(tag),'x':p[0],'y':p[1],
                          'z':p[2] if z_valid else None,'z_valid':z_valid,
                          'z_clamped':result.get('z_clamped',False),
                          'fix_valid':result['fix_valid'],
                          'received_s':t,'wall_s':wall,'fix_age_s':d['fix_age_ms']/1000,'eldercare':elder}
        # The UI buffer cannot be used as an audit log; explicit ring limit.
        emitted=[{'topic':m[1],'payload':m[2],'retain':m[3]} for m in self.broker.messages[start:] if m[0]=='ha-simulation']
        self.broker.messages[:]=self.broker.messages[-1000:]
        return {'evidence':EVIDENCE_OFFLINE_REPLAY,'configuration_evidence':self.cfg['evidence'],
                'frame_id':self.cfg['frame_id'],'wall_s':wall,'wall_s_source':wall_source,
                'position':result,'zone':self.bridge.tag_zone.get(tag),
                'eldercare':elder,'baseline_experiment':baseline,'external_notifications':'NONE',
                'simulated_alert_messages':messages,
                'ha_simulated_messages':emitted}
    def _zone_csi_hint(self,zone,now_s):
        """True = todos los nodos CSI frescos de la zona ven la estancia vacia.

        None = sin observacion fresca (se limpia el hint anterior). Los nodos
        de la zona se agregan con AND: un solo nodo con presencia => False.
        """
        if zone is None:return None
        now_ms=int(now_s*1000);values=[]
        for node,z in self.cfg.get('zone_nodes',{}).items():
            if z!=zone:continue
            at,active=self.consumer.csi.get(str(node),(None,None))
            if at is None:continue
            age=now_ms-at
            # CSI is ~1 Hz: its own freshness window, NOT the UWB max_age_ms.
            if 0<=age<=self.cfg.get('csi_max_age_ms',2000):values.append(active)
        if not values:return None
        return not any(values)
    def ingest_udp(self,packet,source_ip,received_s,node_keys=None):
        """Paquete edge-vitals de 32B (o sobre firmado de 48B si node_keys)
        -> Consumer (mismo camino validado) + hint CSI de zona para los
        ElderMonitor que ya estan en esa zona. Sin node_keys: legacy/sim."""
        obs=self.consumer.ingest_udp(packet,source_ip,self.cfg.get('udp_sources',{}),int(received_s*1000),node_keys=node_keys)
        zone=obs['room_id'];hint=self._zone_csi_hint(zone,received_s)
        if hint is not None:
            for m in self.elders.values():
                if m.zone==zone:m.update_csi_hint(hint)
        return obs
    def tick(self,t,wall_t=None):
        return self.alerts.tick(t if wall_t is None else wall_t)
    def data_event(self,tag,kind,t,wall_t=None):
        wall=t if wall_t is None else wall_t
        return self.alerts.procesar(dict(source='eldercare',type=kind,tag=tag,evidence_t=wall),wall)
    def snapshot(self,t):
        tags=[{k:v for k,v in row.items() if k not in ('received_s','fix_age_s','eldercare')} | {'age_s':max(0,t-row['received_s'])+row['fix_age_s']} for row in self.latest.values()]
        return build_snapshot(evidence=EVIDENCE_SIMULADO,generated_at_s=t,bridge_availability='online',tags=tags,zones=self.cfg['plan']['zones'],eldercare=[dict(v['eldercare'],tag=k) if t-v['received_s']<=10 else {'tag':k,'state':'NO_DATOS','fall':'NOT_INFERRED'} for k,v in self.latest.items()],notes=['Pipeline local SIMULADO. No prueba hardware ni presencia real.'])
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',required=True);ap.add_argument('--input');ap.add_argument('--serve',action='store_true');ap.add_argument('--duration-s',type=float);ap.add_argument('--tokens-file');ap.add_argument('--port',type=int,default=8771)
    a=ap.parse_args();path=Path(a.config);p=Product(json.loads(path.read_text()),path.parent)
    if a.serve:
        sys.path.insert(0,str(ROOT/'service'))
        from service import LiveService
        from operator_http import OperatorHTTP
        import time
        if not a.tokens_file:ap.error('--tokens-file outside repository required for --serve')
        svc=LiveService(p,p.cfg.get('service',{'schema':SCHEMA_SERVICE,'mqtt':{'mode':'sim'}}))
        http=OperatorHTTP(svc,a.tokens_file,port=a.port)
        svc.start();http.start()
        try:
            if a.duration_s:time.sleep(a.duration_s)
            else:
                while True:time.sleep(3600)
        except KeyboardInterrupt:pass
        finally:http.stop();svc.stop()
        return 0
    if not a.input:ap.error('--input or --serve required')
    with open(a.input) as f:
        for line in f:
            try:print(json.dumps(p.step(json.loads(line)),allow_nan=False))
            except (ValueError,KeyError,TypeError) as e:print('REJECTED '+str(e),file=sys.stderr);return 2
    return 0
if __name__=='__main__':sys.exit(main())
