"""Local host consumer: actual UWB MQTT schema + explicit normalized CSI advisory.
No network by default, no alarms, no cloud, no credentials or clinical inference.
CSI firmware is UDP ADR-018, NOT native MQTT. Its local optional UDP adapter is below.
"""
import argparse,json,math,re,subprocess,sys,time,struct,threading,socket
from pathlib import Path
class Consumer:
    def __init__(self, anchors, solver, zone_nodes, max_age_ms=1000):
        self.anchors=anchors; self.solver=solver; self.zone_nodes=zone_nodes
        self.max_age_ms=max_age_ms; self.last={}; self.csi={};self.observations={}
    def ingest_udp(self, packet, source_ip, allowed_sources, received_ms=None):
        # Actual packed LE edge_vitals_pkt_t,32bytes. No invented device boot ID.
        if len(packet)!=32:raise ValueError('UDP length')
        magic,node,flags,br,hr,rssi,count,res,motion,presence,ts,res2=struct.unpack('<IBBH IbB2sffII',packet)
        node=str(node)
        if magic!=0xC5110002 or allowed_sources.get(node)!=source_ip or node not in self.zone_nodes:raise ValueError('UDP source/magic')
        if flags & ~7 or not math.isfinite(motion) or not math.isfinite(presence):raise ValueError('UDP values')
        key=('udp',node)
        # No wire boot ID: reset/reorder/wrap is ambiguous. Fail closed until
        # operator restarts session, not fabricate association or reset epoch.
        if ts<=self.last.get(key,-1):raise ValueError('UDP clock/reorder; operator must re-establish session')
        self.last[key]=ts
        now=received_ms if received_ms is not None else time.monotonic_ns()//1000000
        self.csi[node]=(now,bool(flags&1))
        self.observations[node]={'schema':'lazarillo/csi/observation/1','node_id':int(node),'room_id':self.zone_nodes[node],'ts_ms':ts,'presence':bool(flags&1),'presence_confirmed':None,'fall':bool(flags&2),'motion':bool(flags&4),'breathing_bpm':br/100 if br else None,'heartrate_bpm':hr/10000 if hr else None,'rssi_dbm':rssi,'n_persons':count,'presence_score':presence,'motion_energy':motion,'evidence_path':'unknown'}
    def ingest(self,topic,payload,received_ms=None):
        now=received_ms if received_ms is not None else time.monotonic_ns()//1000000
        d=json.loads(payload) if isinstance(payload,(str,bytes)) else payload
        if not isinstance(d,dict):raise ValueError('object required')
        m=re.fullmatch(r'lazarillo/csi/([A-Za-z0-9_-]+)/activity',topic)
        if m:
            node=m[1]
            if node not in self.zone_nodes or type(d.get('active')) is not bool:raise ValueError('unknown node or activity')
            seq=d.get('seq');boot=d.get('boot_id')
            if type(seq)is not int or seq<0 or type(boot)is not int or boot<0:raise ValueError('CSI identity')
            key=('csi',node,boot)
            if seq<=self.last.get(key,-1):raise ValueError('reordered CSI')
            self.last[key]=seq;self.csi[node]=(now,d['active']);return None
        m=re.fullmatch(r'uwb/tag/(\d+)/status',topic)
        if not m:raise ValueError('unsupported topic')
        tag=int(m[1]);seq=d.get('seq');boot=d.get('boot_id')
        if d.get('tag_id')!=tag or type(boot)is not int or boot<0 or type(seq)is not int or seq<0:raise ValueError('UWB identity')
        key=('uwb',tag,boot)
        if seq<=self.last.get(key,-1):raise ValueError('reordered UWB')
        age=d.get('fix_age_ms')
        if d.get('units')!='m' or d.get('fix_valid')is not True or d.get('z_clamped')is not False or type(age)is not int or age<0 or age>self.max_age_ms:raise ValueError('invalid/stale fix')
        p=[d['position'].get(k) for k in ('x','y','z')]
        finite=lambda x:type(x)in(int,float) and math.isfinite(x)
        if not all(map(finite,p)):raise ValueError('nonfinite position')
        # Current firmware lacks per-range ages/uncertainties: do NOT fabricate
        # them from packet time. Numerical refinement requires explicit offline
        # experiment metadata, not fields guessed from RSSI or fixed sigmas.
        position=p; mode='UWB_ONLY_CSI_ADVISORY'; refined=False
        ranges=d.get('experiment_ranges')
        if ranges is not None:
            if d.get('evidence')!='SIMULATED':raise ValueError('range experiment must be simulated')
            fields=[tag,boot,1,now*1000000,self.max_age_ms*1000000,*p,len(ranges)]
            for r in ranges:
                a=self.anchors[str(r['anchor_id'])]
                vals=[*a,r['range_m'],r['uncertainty_m'],r['quality']]
                if not all(map(finite,vals)):raise ValueError('invalid range')
                fields.extend([r['anchor_id'],*vals])
            out=subprocess.run([self.solver],input=' '.join(map(str,fields)),text=True,capture_output=True,check=True).stdout.split()
            position=list(map(float,out[:3]));refined=True;mode='SIMULATED_RANGE_REFINEMENT_CSI_ADVISORY'
        self.last[key]=seq
        advisory={node:{'zone':self.zone_nodes[node],'active':active,'freshness':'RECEIVE_AGE_ONLY','device_boot':'UNKNOWN'} for node,(at,active) in list(self.csi.items()) if 0<=now-at<=self.max_age_ms}
        return {'tag_id':tag,'boot_id':boot,'seq':seq,'position_m':position,'mode':mode,'refined':refined,'csi':advisory,'csi_person_association':'UNKNOWN','alarm_control':'NONE','evidence':d.get('evidence','UNVERIFIED_TRANSPORT')}
def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--solver',required=True);p.add_argument('--broker');p.add_argument('--udp-port',type=int);p.add_argument('--udp-bind',default='127.0.0.1');p.add_argument('--port',type=int,default=1883);a=p.parse_args()
    cfg=json.loads(Path(a.config).read_text());c=Consumer(cfg['anchors_m'],a.solver,cfg['zone_nodes'])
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
                client.subscribe('lazarillo/csi/+/activity')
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
