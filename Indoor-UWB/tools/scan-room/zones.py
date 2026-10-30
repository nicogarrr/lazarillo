"""SIMULATED shared plan -> HA/elder care/sport payloads. Never sends MQTT.
Not medical monitoring. No fall inference. Horizontal positions only.
"""
import math

def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def validate(plan):
    if plan.get('version')!=1 or plan.get('units')!='m':raise ValueError('version1/meters required')
    zones=plan.get('zones');ids=set()
    if not isinstance(zones,list) or not zones or len(zones)>100:raise ValueError('zones required')
    for z in zones:
        name=z.get('id');p=z.get('polygon')
        if not isinstance(name,str) or not name or name in ids:raise ValueError('unique zone ids required')
        ids.add(name)
        if not isinstance(p,list) or not 3<=len(p)<=100:raise ValueError('polygon3..100 vertices')
        if any(not isinstance(q,list) or len(q)!=2 or any(not finite(v) or abs(v)>500 for v in q) for q in p):raise ValueError('invalid point')
        edges=list(zip(p,p[1:]+p[:1]))
        def orient(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        for i,(a,b) in enumerate(edges):
            if math.dist(a,b)<1e-6:raise ValueError('duplicate vertices')
            for j,(c,d) in enumerate(edges):
                if j<=i or (j-i) in (1,len(edges)-1):continue
                if orient(a,b,c)*orient(a,b,d)<=0 and orient(c,d,a)*orient(c,d,b)<=0 and max(min(a[0],b[0]),min(c[0],d[0]))<=min(max(a[0],b[0]),max(c[0],d[0])) and max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1])):
                    raise ValueError('self intersecting polygon')
        area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(p,p[1:]+p[:1]))
        if abs(area)<1e-6:raise ValueError('degenerate polygon')
    return plan

def inside(p,poly):
    # Boundary excluded so a shared doorway boundary is UNKNOWN.
    x,y=p;hit=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        cross=(x-a[0])*(b[1]-a[1])-(y-a[1])*(b[0]-a[0])
        if abs(cross)<1e-8 and min(a[0],b[0])-1e-8<=x<=max(a[0],b[0])+1e-8 and min(a[1],b[1])-1e-8<=y<=max(a[1],b[1])+1e-8:return False
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:hit=not hit
    return hit

class Monitor:
    def __init__(self,plan,immobile_s=60,radius_m=.25,max_gap_s=2):
        if any(not finite(v) or v<=0 for v in (immobile_s,radius_m,max_gap_s)):raise ValueError('positive finite monitor limits required')
        self.plan=validate(plan);self.threshold=immobile_s;self.radius=radius_m;self.gap=max_gap_s
        self.last=None;self.zone=None;self.enter=None;self.origin=None;self.still=None
    def reset(self):self.zone=self.enter=self.origin=self.still=None
    def step(self,t,x,y,fix_valid=True,age_ms=0):
        if not finite(t) or (self.last is not None and t<=self.last):raise ValueError('strictly increasing finite timestamps')
        gap=self.last is not None and t-self.last>self.gap;self.last=t
        valid=fix_valid is True and finite(age_ms) and 0<=age_ms<=500 and finite(x) and finite(y)
        candidates=[z['id'] for z in self.plan['zones'] if inside((x,y),z['polygon'])] if valid else []
        zone=candidates[0] if len(candidates)==1 else None
        if not valid or zone is None or gap:self.reset()
        if valid and zone is not None:
            if zone!=self.zone:self.zone=zone;self.enter=t;self.origin=(x,y);self.still=t
            if math.dist((x,y),self.origin)>self.radius:self.origin=(x,y);self.still=t
        return {'label':'SIMULATED; NOT medical or RF validation','zone':self.zone or 'UNKNOWN',
                'position_m':[x,y] if valid else None,'dwell_s':t-self.enter if self.enter is not None else None,
                'immobility_indicator':(t-self.still>=self.threshold) if self.still is not None else None,
                'fall':'NOT_INFERRED','ha_mqtt_preview':{'topic':'lazarillo/sim/tag/demo/zone','payload':self.zone or 'UNKNOWN','retain':False},
                'sport_position_valid':bool(valid and self.zone is not None)}
