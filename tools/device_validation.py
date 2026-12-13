"""Read an existing, isolated matched pair. Never runs a solver or publishes a training case."""
from app import device as dev
from app.store import WSROOT,ROOT,decode,sha,put,digest
from pathlib import Path
import json,tempfile,zipfile,sys,re

def evidence(key):
    if not re.fullmatch(r'xa-device-[a-f0-9]{8}',key):raise ValueError('invalid fixture')
    vid='gr86-zn8'
    name,g,body=dev.inputs(vid)
    root=WSROOT/key
    out=ROOT/'work/active-verification'
    out.mkdir(exist_ok=True)
    results={}
    for state in ('off','both'):
        case=root.with_name(key+('-off' if state=='off' else ''))
        for f in ['points','faces','boundary','owner','neighbour']:
            rel='constant/polyMesh/'+f
            assert sha(case/rel)==sha(root/rel)
        meta=decode(case/'info.json')
        p=dev.Setup(state=state).model_dump()
        test=(case/'log.check').read_text()
        assert 'Mesh OK.' in test and 'Number of regions: 1 (OK)' in test
        assert all('End' in (case/n).read_text()for n in ('log.solve','log.resume'))
        axes,cells,_,_,_=dev.mesh.grid(g,body,p,meta['plan'])
        assert int((cells==0).sum())==meta['cell_count']
        meta['probe']=dev.mesh.probe_slice(axes,cells,meta['plan'],p)
        meta['steps']=240
        with tempfile.TemporaryDirectory() as temp:
            merged=Path(temp)
            for f in (case/'postProcessing').glob('*/0/*.dat'):
                other=f.parent.parent/'100'/f.name
                target=merged/f.relative_to(case)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(f.read_bytes()+b'\n'+other.read_bytes())
            r=dev.analyse(merged,meta,p,g,(case/'log.resume').read_text(),test)
        r['slice']=dev.gap_field(case,meta,140)
        r['restarted_at']=100
        archive=out/(key+'-'+state+'.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for folder in ('0','system','postProcessing'):
                for f in (case/folder).rglob('*'):
                    if f.is_file():z.write(f,f.relative_to(case).as_posix())
            for f in ('constant/transportProperties','constant/turbulenceProperties','log.check','log.solve','log.resume','info.json'):
                z.write(case/f,f)
        r['proof_sha256']=sha(archive)
        results[state]=r
        print(state,r['values'],r['warnings'],r['pressure_residual'],r['mass_error_ratio'],r['fluid_W'],r['reaction_down_N'])
    title='GR86 · 72 km/h 停机与联动验证'
    data=dict(title=title,vehicle_id=vid,geometry_sha=sha(body),job=dict(device=dict(state='both'),name=title+' · E 联动'),
        results=results,comparisons=dev.contrasts(results,72),training_eligible=False,engineering_release=False,
        source=key)
    print(data['comparisons'])
    dest=out/'report.json'
    dest.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),'utf8')
    return data

if __name__=='__main__':
    data=evidence(sys.argv[1])
    if '--save-proof' in sys.argv:
        from app.publication import upload
        upload(ROOT/'work/active-verification')
        put('device_evidence','proof-'+digest(data)[:14],data)
