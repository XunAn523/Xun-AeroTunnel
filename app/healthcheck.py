"""Validate compatibility for a local install without printing secrets."""
from app.store import *
import importlib.metadata as lib
if __name__=='__main__':
    setup()
    for k in ['fastapi','uvicorn','pydantic','mcp','httpx']:
        print(k,lib.version(k))
    print(res.verify(BASE))
    print(run_py('app.dependencies'))
    subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','bash','-c','source /usr/lib/openfoam/openfoam2412/etc/bashrc && test "$WM_PROJECT_VERSION" = v2412 && command -v simpleFoam && command -v snappyHexMesh'],check=True)
