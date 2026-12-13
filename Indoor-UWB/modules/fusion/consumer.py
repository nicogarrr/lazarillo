"""Local host consumer: actual UWB MQTT schema + explicit normalized CSI advisory.
No network by default, no alarms, no cloud, no credentials or clinical inference.
CSI firmware is UDP ADR-018, NOT native MQTT. Its local optional UDP adapter is below.
The MQTT ``lazarillo/csi/<node>/activity`` topic is LEGACY/TEST-ONLY: no firmware
producer exists; the real CSI path is edge-vitals UDP -> Product.ingest_udp.
"""
import argparse,json,math,re,subprocess,sys,time,threading,socket
from pathlib import Path

# Unica definicion de formato wire y de tópicos: nada de literales duplicados.
from csi_wire import (BREATHING_SCALE, HEARTRATE_SCALE, packet_node_id,
                      unpack_edge_vitals, verify_edge_vitals)
from z_observability import assess_z
from ble_band import validate_observation as validate_ble_observation
_MQTT = Path(__file__).resolve().parents[2] / "mqtt"
if str(_MQTT) not in sys.path:
    sys.path.insert(0, str(_MQTT))
from lazarillo_topics import (  # noqa: E402
    ALERTAS_TOPIC, BAND_EVENT_FILTER, CSI_ACTIVITY_FILTER, csi_activity_topic,
    parse_band_event_topic, parse_csi_activity_topic)
def frame_key(raw):
    """Frame key u32 for the Rust IPC from an int or a stable string.

    The product config names frames as text (e.g. "demo-meters-floor0") while
    the solver FrameKey uses u32. Hashing is deterministic (FNV-1a 32); it is
    a namespace, not a measured frame id. Collisions are possible but a wrong
    match still requires explicit experiment metadata and CSI never gates
    alarms. ints must fit u32.
    """
    if isinstance(raw,bool) or raw is None:
        raise ValueError('frame_id entero/string requerido')
    if isinstance(raw,int):
        if not 0<=raw<=0xFFFFFFFF: raise ValueError('frame_id entero fuera de u32')
        return raw
    if isinstance(raw,str) and raw:
        h=2166136261
        for b in raw.encode('utf-8'):
            h^=b; h=(h*16777619)&0xFFFFFFFF
        return h
    raise ValueError('frame_id entero/string no vacio requerido')

class Consumer:
    def __init__(self, anchors, solver, zone_nodes, max_age_ms=1000, frame_id=None,
                 csi_max_age_ms=2000, solver_timeout_s=2.0,
                 ble_band_enabled=False, ble_max_age_ms=120000):
        if not (isinstance(max_age_ms,int) and not isinstance(max_age_ms,bool) and max_age_ms>0):
            raise ValueError('max_age_ms entero positivo requerido')
        if not (isinstance(csi_max_age_ms,int) and not isinstance(csi_max_age_ms,bool) and csi_max_age_ms>0):
            raise ValueError('csi_max_age_ms entero positivo requerido')
        if not (isinstance(solver_timeout_s,(int,float)) and not isinstance(solver_timeout_s,bool)
                and math.isfinite(solver_timeout_s) and solver_timeout_s>0):
            raise ValueError('solver_timeout_s positivo y finito requerido')
        self.anchors=anchors; self.solver=solver; self.zone_nodes=zone_nodes
        # UWB freshness (fix_age_ms) and CSI freshness are INDEPENDENT: CSI
        # edge-vitals default to 1 Hz, so a 500 ms UWB window would expire
        # every CSI observation between packets. UWB freshness is unchanged.
        self.max_age_ms=max_age_ms; self.csi_max_age_ms=csi_max_age_ms
        self.solver_timeout_s=float(solver_timeout_s); self.frame_id=frame_id
        # Pulsera BLE host: APAGADA por defecto (flag ble_band_enabled).
        # No hay pulsera real; el unico productor es el simulado de
        # ble_band.py y sus observaciones van etiquetadas SIMULATED. Con
        # el flag apagado el topico se rechaza, no se traga en silencio.
        if type(ble_band_enabled) is not bool:
            raise ValueError('ble_band_enabled debe ser bool')
        if not (isinstance(ble_max_age_ms,int) and not isinstance(ble_max_age_ms,bool) and ble_max_age_ms>0):
            raise ValueError('ble_max_age_ms entero positivo requerido')
        self.ble_band_enabled=ble_band_enabled; self.ble_max_age_ms=ble_max_age_ms
        self.ble_band={}
        self.last={}; self.csi={};self.observations={}
    def ingest_udp(self, packet, source_ip, allowed_sources, received_ms=None,
                   node_keys=None):
        # Actual packed LE edge_vitals_pkt_t, 32 bytes. No invented device boot ID.
        # Formato y validaciones de cable viven en csi_wire.py (unica copia).
        # Auth de nodo (opt-in): con node_keys no vacio SOLO entra el sobre
        # firmado de 48B con la clave de ese nodo; la trama legacy de 32B se
        # rechaza aunque la IP este en la allowlist. Sin claves (simulacion/
        # replay) el comportamiento es el historico, byte a byte.
        if node_keys:
            key=node_keys.get(packet_node_id(packet))
            if key is None:raise ValueError('UDP auth')
            packet=verify_edge_vitals(key,packet)
        v=unpack_edge_vitals(packet)
        node=v.node
        if allowed_sources.get(node)!=source_ip or node not in self.zone_nodes:raise ValueError('UDP source/magic')
        key=('udp',node)
        # No wire boot ID: reset/reorder/wrap is ambiguous. Fail closed until
        # operator restarts session, not fabricate association or reset epoch.
        if v.ts_ms<=self.last.get(key,-1):raise ValueError('UDP clock/reorder; operator must re-establish session')
        self.last[key]=v.ts_ms
        now=received_ms if received_ms is not None else time.monotonic_ns()//1000000
        self.csi[node]=(now,bool(v.flags&1))
        # ts is device uptime, NOT capture wall time; freshness is receive age
        # only (see freshness note below). presence flags describe the room.
        obs={'schema':'lazarillo/csi/observation/1','node_id':int(node),'room_id':self.zone_nodes[node],'ts_ms':v.ts_ms,'presence':bool(v.flags&1),'presence_confirmed':None,'fall':bool(v.flags&2),'motion':bool(v.flags&4),'breathing_bpm':v.br/BREATHING_SCALE if v.br else None,'heartrate_bpm':v.hr/HEARTRATE_SCALE if v.hr else None,'rssi_dbm':v.rssi,'n_persons':v.count,'presence_score':v.presence,'motion_energy':v.motion,'evidence_path':'unknown'}
        self.observations[node]=obs
        return obs
    def get_csi_observations(self):
        """Copia de las observaciones canonicas construidas desde el cable UDP.

        Es evidencia advisory con ``evidence_path`` explicito: NO se usa para
        inferir persona, confirmar presencia ni decidir alarmas.
        """
        return dict(self.observations)
    def ingest(self,topic,payload,received_ms=None):
        now=received_ms if received_ms is not None else time.monotonic_ns()//1000000
        d=json.loads(payload) if isinstance(payload,(str,bytes)) else payload
        if not isinstance(d,dict):raise ValueError('object required')
        # LEGACY/TEST-ONLY contract: the ESP32 firmware emits 32-byte
        # edge-vitals over UDP, not this MQTT topic. Kept for replay/tests;
        # it is not the primary CSI path. Topic centralizado en lazarillo_topics.
        nodo_csi=parse_csi_activity_topic(topic)
        if nodo_csi is not None:
            node=str(nodo_csi)
            if node not in self.zone_nodes or type(d.get('active')) is not bool:raise ValueError('unknown node or activity')
            seq=d.get('seq');boot=d.get('boot_id')
            if type(seq)is not int or seq<0 or type(boot)is not int or boot<0:raise ValueError('CSI identity')
            key=('csi',node,boot)
            if seq<=self.last.get(key,-1):raise ValueError('reordered CSI')
            self.last[key]=seq;self.csi[node]=(now,d['active']);return None
        band_tag=parse_band_event_topic(topic)
        if band_tag is not None:
            if not self.ble_band_enabled:
                raise ValueError('pulsera BLE apagada (ble_band_enabled=false)')
            obs=validate_ble_observation(d)
            if obs['tag_id']!=band_tag:
                raise ValueError('BLE identity: tag del topico != tag_id')
            seq=obs['seq']
            if seq is not None:
                key=('ble',band_tag)
                if seq<=self.last.get(key,-1):raise ValueError('reordered BLE')
                self.last[key]=seq
            # Advisory con frescura de recepcion: occurred_at es reloj de
            # la pulsera (o del guion simulado), no prueba de captura.
            self.ble_band[band_tag]=(now,obs)
            return None
        m=re.fullmatch(r'uwb/tag/(\d+)/status',topic)
        if not m:raise ValueError('unsupported topic')
        tag=int(m[1]);seq=d.get('seq');boot=d.get('boot_id')
        if d.get('tag_id')!=tag or type(boot)is not int or boot<0 or type(seq)is not int or seq<0:raise ValueError('UWB identity')
        key=('uwb',tag,boot)
        if seq<=self.last.get(key,-1):raise ValueError('reordered UWB')
        age=d.get('fix_age_ms')
        z_clamped=d.get('z_clamped',False)
        if (d.get('units')!='m' or d.get('fix_valid')is not True
                or type(z_clamped)is not bool or type(age)is not int
                or age<0 or age>self.max_age_ms):
            raise ValueError('invalid/stale fix')
        pos=d['position'] if isinstance(d.get('position'),dict) else {}
        finite=lambda x:type(x)in(int,float) and math.isfinite(x)
        x,y=pos.get('x'),pos.get('y')
        if not (finite(x) and finite(y)):raise ValueError('nonfinite position')
        # z_clamped=true means the firmware floor fix rejected an out-of-band
        # z this cycle and kept the previous one: z is NOT a measurement. The
        # x/y fix is still usable. Never feed that z to height rules/solver.
        z_valid=not z_clamped
        z=pos.get('z')
        if z_valid and not finite(z):raise ValueError('nonfinite position')
        if not z_valid:z=None  # stale retained z: never forwarded as usable
        p=[x,y,z]
        # Current firmware lacks per-range ages/uncertainties: do NOT fabricate
        # them from packet time. Numerical refinement requires explicit offline
        # experiment metadata, not fields guessed from RSSI or fixed sigmas.
        position=p; mode='UWB_ONLY_CSI_ADVISORY'; refined=False
        rms=None; rejected=[]; rejected_count=0; solver_error=None
        frame=None; time_basis=None
        # Sin rangos no hay geometria que juzgar: la z del firmware queda
        # como estaba (z_valid segun z_clamped) y la observabilidad es
        # UNKNOWN, no un aprobado inventado.
        z_obs={'status':'UNKNOWN','observable':None,'reason':'sin_rangos'}
        ranges=d.get('experiment_ranges')
        if ranges is not None and not z_valid:
            solver_error='z_clamped: refinamiento 3D omitido (x/y validos)'
        elif ranges is not None:
            if d.get('evidence')!='SIMULATED':raise ValueError('range experiment must be simulated')
            # Frame comes from the payload or the product config; never a
            # hardcoded 1. Validated as int/u32 or stable string hash.
            frame=frame_key(d.get('frame_id',self.frame_id))
            # There is no device capture timestamp in the current UWB status,
            # so the solver's at_ns is the RECEIVE time (received_ms), not an
            # invented device clock. Times are only used for staleness.
            time_basis='RECEIVE_TIME'
            fields=[tag,boot,frame,now*1000000,self.max_age_ms*1000000,*p,len(ranges)]
            for r in ranges:
                a=self.anchors[str(r['anchor_id'])]
                vals=[*a,r['range_m'],r['uncertainty_m'],r['quality']]
                if not all(map(finite,vals)):raise ValueError('invalid range')
                fields.extend([r['anchor_id'],*vals])
            # Solver command is a path/binary or an explicit argv sequence
            # (tests use the current Python interpreter + a sleeper script).
            cmd=list(self.solver) if isinstance(self.solver,(list,tuple)) else [self.solver]
            try:
                proc=subprocess.run(cmd,input=' '.join(map(str,fields)),text=True,
                                    capture_output=True,check=True,
                                    timeout=self.solver_timeout_s)
            except subprocess.TimeoutExpired as e:
                # A hung solver must not hang the person pipeline.
                solver_error='TimeoutExpired: solver > %.3g s'%self.solver_timeout_s
                mode='UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED'
            except (subprocess.SubprocessError,OSError) as e:
                # Solver failure is NOT fatal for the person pipeline: keep the
                # validated UWB-only position and label the degradation.
                solver_error='%s: %s'%(type(e).__name__,str(e)[:300])
                mode='UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED'
            else:
                out=proc.stdout.split()
                try:
                    if len(out)<3:raise ValueError('salida truncada')
                    cand=list(map(float,out[:3]));out_rms=float(out[3]) if len(out)>=4 else None
                except ValueError as e:
                    solver_error='solver output: %s'%e
                    mode='UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED'
                else:
                    if not all(math.isfinite(x) for x in cand) or (out_rms is not None and not math.isfinite(out_rms)):
                        solver_error='solver devolvio valores no finitos'
                        mode='UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED'
                    else:
                        position=cand;refined=True
                        mode='SIMULATED_RANGE_REFINEMENT_CSI_ADVISORY'
                        rms=out_rms
                        try:
                            if len(out)>=5:
                                rejected_count=int(out[4])
                                ids=[int(x) for x in out[5:5+rejected_count]]
                                rejected=ids if len(ids)==rejected_count else []
                        except ValueError:
                            rejected=[];rejected_count=0
                        # Puerta de observabilidad de z: un numero finito
                        # del solver no prueba que la altura este medida
                        # (amplificacion CRLB o espejo coplanar plausible).
                        # Si no es observable se anula SOLO la z y se
                        # conserva x/y refinado, como con z_clamped. Las
                        # anclas rechazadas por el solver no cuentan: la
                        # geometria que juzga es la que de verdad se uso.
                        usados=[r for r in ranges
                                if r['anchor_id'] not in rejected]
                        z_obs=assess_z(
                            [self.anchors[str(r['anchor_id'])] for r in usados],
                            position,
                            [r['uncertainty_m'] for r in usados])
                        if not z_obs['observable']:
                            position=[position[0],position[1],None]
                            z_valid=False
        self.last[key]=seq
        advisory={node:{'zone':self.zone_nodes[node],'active':active,'freshness':'RECEIVE_AGE_ONLY','max_age_ms':self.csi_max_age_ms,'device_boot':'UNKNOWN'} for node,(at,active) in list(self.csi.items()) if 0<=now-at<=self.csi_max_age_ms}
        # Pulsera: solo advisory fresco por edad de recepcion; nunca toca
        # posicion, modo ni alarmas, y lo simulado se sigue viendo como tal.
        ble_advisory={str(t):dict(obs,freshness='RECEIVE_AGE_ONLY',max_age_ms=self.ble_max_age_ms) for t,(at,obs) in list(self.ble_band.items()) if 0<=now-at<=self.ble_max_age_ms}
        return {'tag_id':tag,'boot_id':boot,'seq':seq,'position_m':position,'fix_valid':d.get('fix_valid'),'z_valid':z_valid,'z_clamped':z_clamped,'z_observability':z_obs,'mode':mode,'refined':refined,'rms_residual_sigma':rms,'rejected_anchors':rejected,'rejected_anchor_count':rejected_count,'frame_key':frame,'range_time_basis':time_basis,'error':solver_error,'csi':advisory,'csi_max_age_ms':self.csi_max_age_ms,'csi_person_association':'UNKNOWN','ble_band':ble_advisory,'ble_band_enabled':self.ble_band_enabled,'ble_person_association':'UNKNOWN','alarm_control':'NONE','evidence':d.get('evidence','UNVERIFIED_TRANSPORT')}
def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--solver',required=True);p.add_argument('--broker');p.add_argument('--udp-port',type=int);p.add_argument('--udp-bind',default='127.0.0.1');p.add_argument('--port',type=int,default=1883);a=p.parse_args()
    cfg=json.loads(Path(a.config).read_text());c=Consumer(cfg['anchors_m'],a.solver,cfg['zone_nodes'],frame_id=cfg.get('frame_id'),csi_max_age_ms=cfg.get('csi_max_age_ms',2000),solver_timeout_s=cfg.get('solver_timeout_s',2.0),ble_band_enabled=cfg.get('ble_band_enabled',False),ble_max_age_ms=cfg.get('ble_max_age_ms',120000))
    def handle(topic,payload):
        try:
            result=c.ingest(topic,payload)
            if result:print(json.dumps(result,allow_nan=False),flush=True)
        except (ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:print('REJECTED '+str(e),file=sys.stderr)
    if a.udp_port:
        def udp_loop():
            sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind((a.udp_bind,a.udp_port))
            while True:
                packet,source=sock.recvfrom(65536)
                try:c.ingest_udp(packet,source[0],cfg.get('udp_sources',{}))
                except ValueError as e:print('REJECTED '+str(e),file=sys.stderr)
        threading.Thread(target=udp_loop,daemon=True).start()
    if a.broker:
        # Opt-in local operator operation only. Never publishes or scans brokers.
        import paho.mqtt.client as mqtt
        client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        def connected(client,userdata,flags,reason,properties):
            if reason==0:
                client.subscribe('uwb/tag/+/status')
                client.subscribe(CSI_ACTIVITY_FILTER)
                if c.ble_band_enabled:client.subscribe(BAND_EVENT_FILTER)
        client.on_connect=connected
        def message(cl,ud,m):
            if m.retain:print('REJECTED retained message (capture age unknown)',file=sys.stderr);return
            handle(m.topic,m.payload)
        client.on_message=message
        client.connect(a.broker,a.port,60);client.loop_forever()
    else:
        for line in sys.stdin:
            v=json.loads(line);handle(v['topic'],v['payload'])
if __name__=='__main__':main()
