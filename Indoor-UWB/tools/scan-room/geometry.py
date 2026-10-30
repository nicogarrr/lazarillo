"""Isolated geometry adapter. Does not infer materials, NLOS bias or RF loss."""
import json
import math

def load_walls(path):
    with open(path) as f:
        d=json.load(f)
    if d.get('version')!=1 or d.get('units')!='m':
        raise ValueError('version1 and meters required')
    walls=d.get('walls')
    if not isinstance(walls,list) or len(walls)>10000:
        raise ValueError('invalid wall count')
    for w in walls:
        if not isinstance(w,list) or len(w)!=2 or any(not isinstance(p,list) or len(p)!=2 for p in w):
            raise ValueError('each wall needs two2D endpoints')
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or abs(v)>500 for p in w for v in p):
            raise ValueError('invalid coordinate')
        if math.dist(*w)<.05: raise ValueError('degenerate wall')
    return walls

def crossings(p,q,walls):
    # Same strict-interior policy as anchor_house.seg_cross. Tangency/collinear
    # and endpoints are ambiguous, deliberately not material/RF classification.
    def o(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    return sum(o(a,b,p)*o(a,b,q)<0 and o(p,q,a)*o(p,q,b)<0 for a,b in walls)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('room');p.add_argument('--ray',nargs=4,type=float,required=True);a=p.parse_args()
    if not all(math.isfinite(v) for v in a.ray):p.error('finite ray required')
    print(json.dumps({'label':'GEOMETRY ONLY, NOT RF/NLOS validation','crossings':crossings(a.ray[:2],a.ray[2:],load_walls(a.room))}))
