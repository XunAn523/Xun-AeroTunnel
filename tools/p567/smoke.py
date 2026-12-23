"""Construct production dictionaries for each archive. No mesh, field sampling or solve."""
import os,json,zipfile,tempfile,contextlib,shutil,re
from unittest.mock import patch
from pathlib import Path
from flow_lab import CAT,ROOT,ref,runtime,launch
import speed_case,stock_run,amgx_solver

def check(src,backend,n,mode):
    with zipfile.ZipFile(ref.HERE/src['archive']) as z:
        g=json.loads(z.read(next(k for k in z.namelist() if k.endswith('/geometry.json'))))
    c=dict(kmh10=round(src['kmh']*10),yaw_deg=0,stl=g['stl_sha256'],parts=src['parts'],
           backend='cpu' if backend=='cpu' else 'amgx',mpi_ranks=n,
           perf={'async':backend=='async','ranks':n,'bind':mode,'mesh':12})
    if backend=='async':c['perf']['plugin']=runtime.gpu_hash()
    template=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike/system'
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='smoke-') as d,contextlib.chdir(d):
        folder=Path(d)
        for sub in ['0','system','constant']:Path(sub).mkdir()
        for name in ['fvSchemes','fvSolution']:shutil.copy(template/name,'system')
        stock_run.RANKS=n
        speed_case.configure(g,c)
        if backend=='async':runtime.configure(folder)
        if backend=='amgx':amgx_solver.configure(folder,'amgx',12)
        assert json.loads(Path('condition.json').read_text())==c
        assert f'numberOfSubdomains {n};' in Path('system/decomposeParDict').read_text()
        ctl=Path('system/controlDict').read_text()
        assert ('libXunPipeline.so' in ctl)==(backend=='async')
        assert ('libXunAmgx.so' in ctl)==(backend=='amgx')
        assert ('solver XunAmgx;' in Path('system/fvSolution').read_text())==(backend!='cpu')
        with patch.object(stock_run,'run',return_value='Time = 1000\nEnd\n') as run:
            stock_run.solve(binding=mode)
            call=next(x.args for x in run.call_args_list if x.args[0]=='simpleFoam')
            assert list(call[1:])==launch(n,mode)
    print('CONFIG OK',src['run'],backend,n,mode)

if __name__=='__main__':
    picks=json.loads((ROOT/'selected.json').read_text())
    for src in CAT:
        p=picks[src['vehicle']]
        check(src,'cpu',p['ranks'],p['mode'])
        check(src,'amgx',12,'default')
        check(src,'async',12,'default')
