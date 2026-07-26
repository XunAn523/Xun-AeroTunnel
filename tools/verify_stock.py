"""Read-only verification of calibration, ZIP, raw data and offline viewer."""
from pathlib import Path
import hashlib, json, re, math, zipfile, csv, statistics, base64, array, sys, struct

root=Path(__file__).resolve().parent.parent
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def check_samples(output, rows, n_cells):
    """Compare VTK samples directly with the archived v2412 binary cell fields."""
    with zipfile.ZipFile(output/'case.zip') as archive:
        def field(name, components):
            raw=archive.read('cayman/1000/'+name)
            assert b'LSB;label=32;scalar=64' in raw[:1024]
            h=re.search(rb'internalField\s+nonuniform\s+List<\w+>\s+(\d+)\s*\(',raw[:2048])
            assert h and int(h[1])==n_cells
            shape=struct.Struct('<'+'d'*components)
            start=h.end()
            assert raw[start+shape.size*n_cells:start+shape.size*n_cells+1]==b')'
            return lambda i: shape.unpack_from(raw,start+i*shape.size)
        velocity=field('U',3)
        pressure=field('p',1)
        seen=set()
        for row in rows:
            i=int(row['cell_id'])
            assert 0<=i<n_cells
            xyz=tuple(float(row[j]) for j in ('x_m','y_m','z_m'))
            assert xyz not in seen
            seen.add(xyz)
            u=velocity(i)
            p=pressure(i)[0]
            vals=(*u,math.hypot(*u),p*1.2,p/450)
            for name,value in zip(('Ux_m_s','Uy_m_s','Uz_m_s','speed_m_s','p_Pa','Cp'),vals):
                # The VTK reader converts binary doubles to floats before CSV export.
                assert math.isclose(value,float(row[name]),rel_tol=3e-7,abs_tol=1e-6), (xyz,name,value,row[name])
    print('Verified directly against 1000/U and 1000/p:',len(rows),'samples')

def check(tag):
    source=root/'model/Porsche_Cayman_S_2011/Porsche_Cayman_S_2011.obj'
    output=root/'results'/tag
    geo=root/'stock-geometry'
    summary=json.loads((output/'summary.json').read_text())
    assert summary['case']==tag and summary['source_sha256']==digest(source)
    floor=bool(summary.get('floor_geometry'))
    surface_pack=output/'geometry.zip' if floor else geo/'CFD.zip'
    assert summary['engineering_release'] is False and summary['checkMesh_fv']
    assert summary['step_window']==[901,1000]
    sums=json.loads((output/'checksums.json').read_text())
    for name,h in sums.items():assert digest(output/name)==h, name
    manifest=root/('underbody-archive.json' if floor else 'stock-archive.json')
    if manifest.exists():
        assert json.loads(manifest.read_text()).get(tag,sums['case.zip'])==sums['case.zip']
    with zipfile.ZipFile(output/'case.zip') as z,zipfile.ZipFile(surface_pack) as surfaces:
        assert not z.testzip() and not surfaces.testzip()
        g=json.loads(z.read('cayman/geometry.json'))
        assert g==json.loads(surfaces.read('geometry.json'))
        assert g['area_m2']==summary['area_m2']
        if 'variant' in g:
            assert g['variant']==summary['variant'] and g['variant']['baseline']=='cayman-qv8oi07i'
            assert set(g['variant']['parameters']).issubset(summary['part_checks'])
            assert json.loads(z.read('cayman/part_checks.json'))==summary['part_checks']
            assert g['area_m2']==1.992355
        else:
            for k,v in g['target_m'].items():assert abs(g['actual_m'][k]-v)<.0001
        for a,b in zip(g['measured_wheelbase_and_tracks_m'],[2.415,1.486,1.528]):assert abs(a-b)<.0001
        for k,v in g['stl_sha256'].items():
            payload=z.read('cayman/constant/triSurface/'+k+'.stl')
            assert payload==surfaces.read(k+'.stl') and hashlib.sha256(payload).hexdigest()==v
        for f in ['Cayman.foam','0/U','constant/polyMesh/faces','1000/U','1000/p','1000/yPlus','1000/k','1000/omega','1000/phi','system/controlDict']:
            z.getinfo('cayman/'+f)
        log=z.read('cayman/log.simpleFoam')
        assert re.search(rb'^End\s*$',log,re.M) and b'FOAM FATAL' not in log
        raw=[p.split() for p in z.read('cayman/postProcessing/car/0/coefficient.dat').splitlines() if p.strip() and not p.startswith(b'#')]
    with (output/'iterations.csv').open(encoding='utf-8-sig') as fi:
        d=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(fi)]
    assert len(d)==len(raw)==1000
    for i,(r,t) in enumerate(zip(d,raw),1):
        assert r['Time']==float(t[0])==i and all(map(math.isfinite,r.values()))
        assert r['Cd']==float(t[1]) and r['Cl']==float(t[4])
        assert abs(r['lift_N']+r['rear_down_N']+r['front_down_N'])<1e-7
    for k,v in summary['stats'].items():
        seq=[r[k] for r in d[-100:]]
        assert abs(statistics.fmean(seq)-v['mean'])<1e-8 and abs(statistics.stdev(seq)-v['sd'])<1e-8
    html=(output/'Cayman.html').read_text(encoding='utf8')
    packed=json.loads(html.split('type="application/json">',1)[1].split('</script>',1)[0])
    assert packed['meta']==summary and '<script src=' not in html
    assert 'car' not in packed and 'data-mode="car"' not in html
    assert sorted(re.findall(r'<button data-mode="([a-z]+)"',html))==['cp','mesh']
    assert len(packed['low'])==summary['underbody_tracks']
    assert summary['seed_rakes']==(31 if floor else 14)
    measurements=summary['underbody']
    with (output/'underbody.csv').open(encoding='utf-8-sig') as fi:
        points=list(csv.DictReader(fi))
    assert len(measurements['stations'])==7
    assert len(points)==measurements['points_per_station']*sum(s.get('available',True) for s in measurements['stations'])
    check_samples(output,points,summary['cells'])
    for st in measurements['stations']:
        pts=[a for a in points if float(a['x_m'])==st['x_m']]
        if not st.get('available',True):
            assert 'variant' in g and not pts and st['partial_Q_m3s'] is None
            continue
        assert len(pts)==measurements['points_per_station']
        assert all(int(a['cell_id'])>=0 for a in pts) and st['column_cells']>0
        avg=statistics.fmean(float(a['speed_m_s']) for a in pts)
        flux=statistics.fmean(float(a['Ux_m_s']) for a in pts)*measurements['width_m']*measurements['height_m']
        assert abs(avg-st['mean_speed_mps'])<1e-5 and abs(flux-st['partial_Q_m3s'])<1e-5
    if floor:
        assert summary['floor_rakes']==17 and (summary['underbody_tracks']>=50 or ('variant' in g and summary['underbody_tracks']>0))
        diffuser=g.get('variant',{}).get('parameters',{}).get('rear_diffuser')
        if not diffuser:
            assert abs(summary['clearance_m']-summary['floor_geometry']['source_min_m'])<.0002
        else:
            # The fins start 60 mm into the ramp, with a 53 mm projection toward the road.
            import io,trimesh,numpy as np
            x0,x1=g['variant']['mounts']['rear_diffuser']['ramp_x']
            w=diffuser['width_mm']/2000
            with zipfile.ZipFile(surface_pack) as surfaces:
                actual=trimesh.load_mesh(io.BytesIO(surfaces.read('body.stl')),file_type='stl')
            xyz=actual.vertices
            zone=(xyz[:,0]>=x0-.0002)&(abs(xyz[:,1])<=w+.0002)
            z_local=xyz[zone,2].min()
            z_source=summary['floor_geometry']['source_min_m']
            assert abs(xyz[~zone,2].min()-z_source)<.0002
            assert abs(summary['clearance_m']-xyz[:,2].min())<.00001
            assert abs(summary['mesh_clearance_m']-summary['part_checks']['minimum_m'])<.00001
            if diffuser['fins']:
                z_fin=.2+.06*math.tan(math.radians(diffuser['angle_deg']))-.053
                assert abs(z_local-z_fin)<.0002
                ends=xyz[zone&(abs(xyz[:,2]-z_fin)<.0002)]
                assert abs(ends[:,0]-(x0+.06)).max()<.0002
                for y in g['variant']['mounts']['rear_diffuser']['fin_y']:
                    assert any(abs(abs(ends[:,1]-y)-.022)<.0002)
            assert abs(summary['mesh_clearance_m']-summary['clearance_m'])<.005
            assert summary['floor_agreement']['unmodified_p95_mm']<=1
            print('diffuser minimum',z_local,'unmodified minimum',xyz[~zone,2].min())
        with (output/'height_checks.csv').open() as fi:
            checks=list(csv.DictReader(fi))
        assert len(checks)==summary['floor_agreement']['samples']
        if diffuser:
            unmodified=[abs(float(a['wall_minus_obj_mm'])) for a in checks if not (
                float(a['calibrated_x'])>x0-.03 and abs(float(a['calibrated_y']))<w+.03)]
            assert len(unmodified)==len(checks)-summary['floor_agreement']['excluded_design_zone']
            assert abs(np.percentile(unmodified,95)-summary['floor_agreement']['unmodified_p95_mm'])<.0001
        diff=[abs(float(a['wall_minus_obj_mm'])) for a in checks]
        assert abs(statistics.median(diff)-summary['floor_agreement']['median_abs_mm'])<1e-4
    print('floor probes',len(points),'tracks',len(packed['low']),'mesh-height error (mm)',summary['floor_agreement'])
    rawcp=array.array('f',base64.b64decode(packed['wall']['cp']))
    assert 6*len(rawcp)==len(base64.b64decode(packed['wall']['x']))
    assert all(map(math.isfinite,rawcp))
    assert len(packed['lines'])+len(packed['low'])==summary['streamlines']
    edges=array.array('I',base64.b64decode(packed['wall']['edges']))
    assert len(edges)%2==0 and len(edges)>summary['wall_faces'] and max(edges)<len(rawcp)
    for l in packed['low']:
        a=array.array('f',base64.b64decode(l))
        assert all(map(math.isfinite,a)) and len(a)%4==0
        for x in [-1,0,1]:
            assert any(abs(a[j]-x)<.07 and abs(a[j+1])<.68 and 0<a[j+2]<.205 for j in range(0,len(a),4))
    ys=set()
    for l in packed['lines']:
        a=array.array('f',base64.b64decode(l))
        assert len(a)%4==0 and len(a)>100 and all(map(math.isfinite,a))
        ys.add(round(a[1],2))
    assert len(ys)>=12
    print(tag, 'verified 1000 rows, 5 CFD surfaces,',len(rawcp),'pressure vertices,',len(packed['lines']),'exterior tracks')
    print('window / Cd mean, std / Cl mean, std / p median')
    for i in range(0,1000,100):
        rows=d[i:i+100]
        print(i+100,*[round(op([r[k] for r in rows]),7) for k in ['Cd','Cl'] for op in (statistics.fmean,statistics.stdev)],round(statistics.median(r['res_p'] for r in rows),7))

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use a normal Python interpreter without -O')
    check(sys.argv[1] if len(sys.argv)>1 else next(iter(json.loads((root/'underbody-archive.json').read_text()))))
