"""Reproduce one geometry-only candidate from the licensed Redwood derivative.
Not wall segmentation ground truth: a vertical2D line may also be furniture.
"""
import json,hashlib,struct,math,sys
from pathlib import Path
import numpy as np
from geometry import crossings,load_walls
p=Path(sys.argv[1]);blob=p.read_bytes();off=blob.index(b'end_header\n')+len(b'end_header\n')
a=np.frombuffer(blob[off:],dtype=[('p','<f4',(3,)),('rgb','u1',(3,))])['p']
# Zup conventional file; viewer x,z=(source x,-source y). Slice at height
# .75..1.25m above candidate floor -25.95, hand-assumed from distribution.
s=a[(a[:,2]>-25.20)&(a[:,2]<-24.70)][:,0:2].astype(float);s[:,1]*=-1
rng=np.random.default_rng(17);best=None
for k in range(300):
 u,v=s[rng.choice(len(s),2,replace=False)];d=v-u;length=np.linalg.norm(d)
 if length<1:continue
 d/=length;n=np.array([-d[1],d[0]]);dist=np.abs((s-u)@n);ok=dist<.025
 if best is None or ok.sum()>best[0]:best=(int(ok.sum()),u,d,ok)
count,u,d,ok=best
q=(s[ok]-u)@d;lo,hi=np.quantile(q,[.02,.98]);ends=[u+d*lo,u+d*hi];mid=sum(ends)/2;n=np.array([-d[1],d[0]])
room=dict(version=1,units='m',label='REAL FARO scan, NOT Nico/iPhone; candidate geometric plane, NOT confirmed wall or RF',source_sha256=hashlib.sha256(blob).hexdigest(),walls=[[x.tolist() for x in ends]],transform={'up':'Z','meters_per_unit':1,'floor_input':-25.95})
Path('evidence/redwood-candidate.json').write_text(json.dumps(room,indent=2)+'\n')
w=load_walls('evidence/redwood-candidate.json');assert crossings(mid-n,mid+n,w)==1;assert crossings(mid+n,mid+2*n,w)==0
report=dict(points=len(a),bounds=[a.min(0).tolist(),a.max(0).tolist()],slice_points=len(s),line_support=count,tolerance_source_units=.025,span_source_units=float(hi-lo),crossing_ray=[(mid-n).tolist(),(mid+n).tolist()],blocked_count=1,same_side_count=0,metric_scale='assumed1m/unit, not independently surveyed',wall='candidate only; line support not semantic wall proof')
Path('evidence/redwood-validation.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
