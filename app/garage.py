"""Fleet-independent vehicle profile and immutable reusable assembly kits."""
from app.spec import decode,ROOT,digest,normalize,instances
from app.store import put,once,uid,now

def profile(vid,spec,g):
    from app.vehicles import STOCK
    if vid==STOCK:
        g=decode(ROOT/'work/underbody/geometry.json')
        spec=dict(spec,credit='Nieve5677 · CC BY 4.0',source='https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6')
    wheels=g.get('wheels',{})
    def axle(pair):
        pts=[wheels[k]['center_m'] for k in pair if k in wheels]
        return [sum(axis)/len(pts) for axis in zip(*pts)] if pts else None
    boxes={}
    for k,w in wheels.items():
        h=[w['radius_m'],w['width_m']/2,w['radius_m']]
        boxes[k]=[[round(a+s*b,6) for a,b in zip(w['center_m'],h)] for s in [-1,1]]
    return dict(geometry_version=digest([g.get('stl_sha256'),g.get('wheelbase_m'),g.get('area_m2')]),
        source_sha256=g.get('source_sha256'),dimensions=g.get('actual_m'),clearance_m=(g.get('actual_m') or {}).get('clearance'),bounds=g.get('body_bounds_m'),
        frame='X 向后 · Z 向上 · m',front_center= axle(('fl','fr')),rear_center=axle(('rl','rr')),
        wheel_boxes=boxes,credit=spec.get('credit') or '本地导入',source=spec.get('source') or '',
        mounts=['deck','roof','front','rear','left','right'],fixed=vid==STOCK,can_preview=bool(g.get('stl_sha256')),
        wheelbase_m=g.get('wheelbase_m'),area_m2=g.get('area_m2'))

def save(vehicle_id,name,parts,disabled,labels,locked,key):
    from app.vehicles import vehicle_get
    from app.custom import ensure_all
    car=vehicle_get(vehicle_id)
    cfg=normalize(parts);name=name.strip()
    if not name or len(name)>64 or not cfg:raise ValueError('请输入套件名称并至少添加一个零件')
    if (set(disabled)|set(labels)|set(locked))-cfg.keys():raise ValueError('套件包含未知的零件编号')
    if any(not isinstance(s,str) or len(s)>50 for s in labels.values()):raise ValueError('零件名称过长')
    ensure_all(cfg)
    def create(c):
        kid=uid('kit')
        return put('assembly_kit',kid,dict(kit_id=kid,name=name,vehicle_id=vehicle_id,created=now(),
            geometry_version=car['profile']['geometry_version'],parts=cfg,disabled=disabled,
            labels=labels,locked=locked,items=instances(cfg,disabled)),c)
    return once(key,['kit',vehicle_id,name,cfg,disabled,labels,locked],create)

def validate(vehicle_ids,parts,disabled):
    from app.tools import assembly_transfer
    ids=list(dict.fromkeys(vehicle_ids))
    if not ids:raise ValueError('请选择车型')
    out=[]
    for vid in ids:
        try:r=assembly_transfer(vid,parts=parts,disabled=disabled)
        except (ValueError,FileNotFoundError) as exc:r=dict(vehicle_id=vid,valid=False,error=str(exc)[:360])
        out.append(r)
    return dict(items=out,submitted=False,engineering_release=False)
