import os,sys,re
import floor_mesh, cayman_case as case
if __name__=='__main__':
    if not re.fullmatch(r'asm-[0-9a-f]{16}',sys.argv[1]):raise ValueError('Invalid assembly')
    os.environ.update(LAYER_VARIANT='B',FLOOR_FINE='1')
    case.geo=case.HERE/'local-data'/'assemblies'/sys.argv[1]
    case.mesh(True,floor_mesh.configure)
