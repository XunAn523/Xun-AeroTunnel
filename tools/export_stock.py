"""Export full-resolution, recalibrated OBJ and a separate CFD surface package."""
import json, zipfile, shutil, re
from cayman_visual import corrected,OUT,OBJ,sha,DIGEST
from calibrate import ROOT,measure
import numpy as np
def export():
    target=ROOT/'stock-geometry'
    target.mkdir(exist_ok=True)
    xyz,tri,tag,_=corrected()
    surface=xyz[np.unique(tri[(tag<52)|(tag>=108)])]
    body=measure(surface)
    expected=json.loads((OUT/'geometry.json').read_text())
    print('Measured skin',body)
    if any(abs(body[k]-v)>.0005 for k,v in expected['target_m'].items()):raise ValueError('Incorrect dimensions')
    meta=dict(source=OBJ.name,sha256=DIGEST,units='m',verified_skin=body,
              description='Calibrated detailed OBJ for visualization only. Normals regenerated from transformed geometry. SOLVER uses the five separate surfaces in CFD.zip.',
              attribution='Porsche Cayman S 2011 by Nieve5677, according to local download history. CC BY 4.0. OBJ without license metadata.',
              source_page='https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6',
              license='https://creativecommons.org/licenses/by/4.0/')
    p=target/'Cayman-S-2011-calibrated.obj'
    # The original corner indices preserve hard/sharp smoothing group boundaries.
    vn=[]
    for text in OBJ.open():
        if text.startswith('f '):
            face=[int(s.rsplit('/',1)[1])-1 for s in text.split()[1:]]
            for i in range(1,len(face)-1):vn.append([face[0],face[i],face[i+1]])
    vn=np.asarray(vn)
    if vn.shape!=tri.shape or vn.min()!=0:raise ValueError('Corner normal indices')
    normals=np.zeros((vn.max()+1,3))
    face_area=np.cross(xyz[tri[:,1]]-xyz[tri[:,0]],xyz[tri[:,2]]-xyz[tri[:,0]])
    for col in vn.T:np.add.at(normals,col,face_area)
    small=np.linalg.norm(normals,axis=1)<1e-13
    normals[small]=[0,0,1]
    normals/=np.linalg.norm(normals,axis=1)[:,None]
    i=j=0
    with p.open('w',encoding='utf8',newline='\n') as f:
        f.write('# XunAeroTunnel. Modified exterior geometry from Porsche Cayman S 2011 by Nieve5677.\n# '+meta['source_page']+'\n# '+meta['license']+'\n# Units: m. Flow: +X. Up: +Z. See attribution.json.\n')
        for text in OBJ.open():
            if text.startswith('v '):
                text='v %.8f %.8f %.8f\n'%tuple(xyz[i]);i+=1
            elif text.startswith('vn '):
                text='vn %.7f %.7f %.7f\n'%tuple(normals[j]);j+=1
            f.write(text)
    if i!=len(xyz) or j!=len(normals):raise ValueError((i,j))
    shutil.copyfile(OBJ.with_suffix('.mtl'),target/OBJ.with_suffix('.mtl').name)
    meta['calibrated_sha256']=sha(p)
    (target/'attribution.json').write_text(json.dumps(meta,indent=2))
    with zipfile.ZipFile(target/'CFD.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for n in ['body.stl','fl.stl','fr.stl','rl.stl','rr.stl','geometry.json']:
            if n.endswith('stl') and sha(OUT/n)!=expected['stl_sha256'][n[:-4]]:raise ValueError(n)
            z.write(OUT/n,n)
        z.write(target/'attribution.json','attribution.json')
    print('Verified',i,'positions and',j,'normals')
if __name__=='__main__':export()
