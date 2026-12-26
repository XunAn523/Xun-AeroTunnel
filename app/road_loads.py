"""Immutable, per-configuration passive load curves for visual replay. No jobs or extrapolated CFD records."""
import bisect
from app import performance
from app.store import digest

KEYS=('front_down_N','rear_down_N','drag_N')

def signature(r):
    # The performance workbench uses this exact grouping. Never bridge different recipes or geometries.
    return digest([r.get(k) for k in ('vehicle_id','source_sha256','profile_id','recipe','solver','backend',
                   'backend_hash','area_m2','density_kg_m3','wheelbase_m','yaw_deg','step_window')])

class Curve:
    def __init__(self,rows,selected):
        self.group=signature(selected) if selected else None
        by_speed={}
        if selected:
            for r in [selected,*rows]:
                if r['parameters']!=selected['parameters'] or signature(r)!=self.group:continue
                if selected['profile_id']==performance.speed.PROFILE_SPEED and not selected.get('recipe') and r!=selected:continue
                if r.get('yaw_deg')!=0 or r['speed_kmh']<=0:continue
                by_speed.setdefault(r['speed_kmh'],r)
        self.rows=[by_speed[s] for s in sorted(by_speed)]
        self.speeds=sorted(by_speed)
        self.ids=[x['run_id'] for x in self.rows]
        self.loads=[tuple(x['values'][k] for k in KEYS) for x in self.rows]
        self.coefs=[tuple(v/(u*u) for v in f) for f,u in zip(self.loads,self.speeds)]
    def anchors(self):
        return [dict(run_id=r['run_id'],kmh=r['speed_kmh'],quality=r['quality']) for r in self.rows]
    def at(self,v,strict=False):
        if not self.rows:return None,'unavailable',()
        if v<=1e-10:return (0.,0.,0.),'still',()
        i=bisect.bisect_left(self.speeds,v)
        for j in (i,i-1):
            if 0<=j<len(self.rows) and abs(self.speeds[j]-v)<1e-8:
                return self.loads[j],'archive',(self.ids[j],)
        if i==0 or i==len(self.rows):
            if strict:return None,'unavailable',()
            j=0 if not i else i-1
            return tuple(x*v*v for x in self.coefs[j]),'square',(self.ids[j],)
        s=(v-self.speeds[i-1])/(self.speeds[i]-self.speeds[i-1])
        return tuple(((1-s)*a+s*b)*v*v for a,b in zip(self.coefs[i-1],self.coefs[i])),'coefficient',(self.ids[i-1],self.ids[i])

