"""Check all published kits with their real STLs. No assembly writes."""
from app import store,tools,fleet,gpu_fit,objects
import base64,csv
import numpy as np

def stl(path):
    raw=objects.cache(path).read_bytes()
    dt=np.dtype([('normal','<3f4'),('vertices','<9f4'),('attribute','<u2')])
    count=int.from_bytes(raw[80:84],'little')
    if 84+count*50==len(raw):
        return np.frombuffer(raw,dtype=dt,count=count,offset=84)['vertices'].copy().ravel()
    return np.array([float(v) for line in raw.splitlines() if line.strip().startswith(b'vertex ') for v in line.split()[1:]],dtype='f')

def main():
    rows=[]
    for r in fleet.directory():
        if not r['parameters']:continue
        keys=store.instance_keys(r['parameters'])
        folder=store.ASSEMBLIES/r['assembly_id']
        xyz=[stl(folder/(k+'.stl')) for k in keys]
        wall=tools.packed(r['baseline_id'])['wall']
        x=np.frombuffer(base64.b64decode(wall['x']),'<i2').astype('f')/10000
        ix=np.frombuffer(base64.b64decode(wall['i']),'<u4')
        header=np.array([len(x),len(ix),len(keys),*map(len,xyz)],dtype='<u4')
        data=b''.join(a.tobytes() for a in [header,x,ix,*xyz])
        zones=','.join(dict(rear_wing='deck',front_canard='front',rear_diffuser='rear').get(k,'') for k in keys)
        check=lambda backend:gpu_fit.check(r['vehicle_id'],data,12,18,backend,zones)
        a,b=check('cpu'),check('cuda')
        assert b['backend']=='cuda:0',b
        for key,c,g in zip(keys,a['parts'],b['parts']):
            diff=abs(c['vertex_mm']-g['vertex_mm'])
            assert diff<.1
            assert bool(c['crossings'])==bool(g['crossings'])
            assert c['pairs']==g['pairs']
            if c['anchor'] is not None:np.testing.assert_allclose(c['anchor'],g['anchor'],atol=.0002)
            row=dict(run=r['run_id'],vehicle=r['vehicle_id'],part=key,ground_mm=g['ground_mm'],
                     tyre_mm=g['tyre_mm'],cpu_hits=c['crossings'],cuda_hits=g['crossings'],
                     abs_vertex_diff_mm=diff,seat=g['anchor'] is not None)
            rows.append(row);print(row,flush=True)
    with (store.ROOT/'docs/v2/gpu-fit.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

if __name__=='__main__':main()
