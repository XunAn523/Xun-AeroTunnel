"""Isolated zero-yaw CFD points. Never reuse initial fields or results from a previous speed."""
from pathlib import Path
import json, os, re, shutil, sys, tempfile, zipfile, hashlib, copy
import cayman_case as case
import stock_run

def source_file(tag):
    if re.fullmatch(r'flow-[a-z0-9-]{6,40}',tag):
        return case.HERE/'local-data/vehicle-runs'/tag/'result/case.zip'
    if re.fullmatch(r'cayman-[a-z0-9_]{8}',tag):
        return case.HERE/'results'/tag/'case.zip'
    raise ValueError('Invalid mesh source')

def mesh_copy(condition):
    src=source_file(condition['mesh_source'])
    with src.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=condition['archive_sha']:
            raise ValueError('Mesh source checksum mismatch')
    folder=Path(tempfile.mkdtemp(prefix='cayman-',dir=Path.home()/'aero-runs'))
    print('CASE',folder,flush=True)
    with zipfile.ZipFile(src) as archive:
        prefix='vehicle/' if 'vehicle/geometry.json' in archive.namelist() else 'cayman/'
        for item in archive.infolist():
            if not item.filename.startswith(prefix) or item.is_dir():continue
            name=item.filename[len(prefix):]
            if not (name.startswith(('constant/polyMesh/','constant/triSurface/','log.surface.','log.join')) or
                    name in ('geometry.json','part_checks.json','floor_source.csv','system/blockMeshDict',
                             'system/snappyHexMeshDict','system/meshQualityDict','log.blockMesh','log.checkMesh','log.snappyHexMesh')):continue
            if '..' in Path(name).parts or Path(name).is_absolute():raise ValueError('Invalid member')
            to=folder/name
            to.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(item) as source,to.open('wb') as dst:shutil.copyfileobj(source,dst)
    geom=json.loads((folder/'geometry.json').read_text())
    if geom['stl_sha256']!=condition['stl'] or geom.get('variant',{}).get('parameters',{})!=condition['parts']:
        raise ValueError('Mesh geometry mismatch')
    for k,h in geom['stl_sha256'].items():
        with (folder/'constant/triSurface'/(k+'.stl')).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=h:raise ValueError('Mesh STL mismatch')
    for name in ('points','faces','owner','neighbour','boundary'):
        if not (folder/'constant/polyMesh'/name).stat().st_size:raise ValueError('Empty mesh')
    (folder/'0').mkdir()
    (folder/'stages.json').write_text('[]')
    tut=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike'
    for name in ('system/fvSchemes','system/fvSolution','constant/turbulenceProperties','constant/transportProperties'):
        shutil.copy(tut/name,folder/name)
    os.chdir(folder)
    case.write('system/controlDict','application simpleFoam; startFrom startTime; startTime 0; stopAt endTime; endTime 1000; deltaT 1; writeControl timeStep; writeInterval 1000;')
    print('MESH_READY',condition['mesh_source'],flush=True)

def configure(g,c):
    v=c['kmh10']/36
    if type(c['kmh10']) is not int or not 200<=c['kmh10']<=2400 or c['yaw_deg']!=0:raise ValueError('Invalid condition')
    spec=copy.deepcopy(g)
    for wheel in spec['wheels'].values():
        wheel['omega_rad_s']=v/wheel['center_m'][2]
    stock_run.settings(spec)
    # Build on the frozen reference dictionaries. Scope every substitution and
    # fail closed if the reference changes. Shared geometry files stay immutable.
    k=1.5*(.01*v)**2
    for name,new in [('U',f'({v:.14g} 0 0)'),('k',f'{k:.14g}'),('omega',f'{k**.5/(.09**.25*.05):.14g}')]:
        path=Path('0')/name
        text=path.read_text()
        text,n=re.subn(r'internalField uniform [^;]+;',f'internalField uniform {new};',text)
        if n!=1 or 'inlet { type fixedValue; value $internalField;' not in text:raise ValueError(name)
        if name=='U':
            if text.count('value uniform (30 0 0);')!=1:raise ValueError('Ground velocity')
            text=text.replace('value uniform (30 0 0);','value uniform '+new+';')
        path.write_text(text)
    stock_run.change('system/controlDict',[('magUInf 30;',f'magUInf {v:.14g};')])
    Path('condition.json').write_text(json.dumps(c,sort_keys=True,indent=2))
    print('CONDITION',c['kmh10']/10,'km/h · U',v,'m/s · q',.6*v*v,'Pa · yaw 0',flush=True)

def main(job,action,key):
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('v2412 required')
    if not re.fullmatch('flow-[a-f0-9]{14}',job):raise ValueError('Invalid job')
    c=json.loads((case.HERE/'local-data/jobs'/job/'condition.json').read_text())
    if action=='speed_clone':return mesh_copy(c)
    if action=='speed_stock':
        import floor_mesh
        os.environ.update(LAYER_VARIANT='B',FLOOR_FINE='1')
        case.geo=case.HERE/'work/underbody'
        return case.mesh(True,floor_mesh.configure)
    if action!='speed_run' or not re.fullmatch(r'cayman-[a-z0-9_]{8}',key):raise ValueError('Invalid case')
    os.chdir(Path.home()/'aero-runs'/key)
    g=json.loads(Path('geometry.json').read_text())
    if Path('0/U').exists() or g['stl_sha256']!=c['stl']:raise ValueError('Unused matching mesh required')
    case.stages.extend(json.loads(Path('stages.json').read_text()))
    stock_run.check()
    configure(g,c)
    stock_run.solve()

if __name__=='__main__':main(*sys.argv[1:])
