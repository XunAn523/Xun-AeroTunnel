"""Local repair only. The final strict checks still run before decomposition."""
from app.check_mesh import fix
import re,subprocess

def validate(loc):
    if not re.fullmatch('cayman-[a-z0-9_]{8}',loc.name):raise ValueError('Invalid case')
    try:fix(loc)
    except ValueError:
        log=loc/'log.join2'
        if not log.exists():raise
        errors=[line for line in log.read_text().splitlines() if '***' in line]
        if not errors or any(not re.search(r'Concave cells|Error in face tets',x) for x in errors):raise
        from app.vehicle_relax import relax
        if not relax(loc,'constant/polyMesh',3,.35):raise ValueError('MESH_CHECK_FAILED internal prism')
    cmd=f'source /usr/lib/openfoam/openfoam2412/etc/bashrc && cd ~/aero-runs/{loc.name} && checkMesh -allTopology -meshQuality >log.preQuality'
    subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','bash','-c',cmd],check=True,creationflags=0x8000000)
    log=(loc/'log.preQuality').read_text()
    if 'Mesh OK.' in log:return
    if not re.search(r'non-orthogonality >\s+58 degrees\s*:\s*[1-9]',log):raise ValueError('MESH_CHECK_FAILED preQuality')
    from app.vehicle_quality import tune
    tune(loc)
