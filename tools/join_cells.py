"""Join locally underdetermined prism cells to an adjacent cell.
Preserve every boundary face and rerun checkMesh independently afterwards."""
from mesh_audit import read
import numpy as np
from numba import njit
from pathlib import Path
import re,sys,shutil

@njit(cache=True)
def remap_faces(order,flip,off,ids):
    new=np.empty(len(order)+1,dtype=np.int32)
    flat=np.empty_like(ids)
    j=0
    for k,i in enumerate(order):
        new[k]=j
        start=off[i]; end=off[i+1]
        for t in range(end-start):
            flat[j]=ids[end-1-t] if flip[i] else ids[start+t]
            j+=1
    new[len(order)]=j
    return new,flat[:j]

def join(src,dst,fix_weights=False,alternative=None):
    a=read(src/'owner')[0];b=read(src/'neighbour')[0];n=len(b)
    off,p=read(src/'faces');idx=read(src/'faces',off=p)[0];pts=read(src/'points',True)[0].reshape((-1,3))
    label=(src/'sets/underdeterminedCells').read_text()
    bad=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',label)[1],sep=' ',dtype='i4')
    if fix_weights and (src/'sets/lowWeightFaces').exists():
        content=(src/'sets/lowWeightFaces').read_text()
        faces=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',content)[1],sep=' ',dtype='i4')
        # Keep the larger cell at each offending interface. Use face-centre distances.
        cells=np.unique(np.r_[a[faces],b[faces]])
        focus=np.flatnonzero(np.isin(a,cells)|np.r_[np.isin(b,cells),np.zeros(len(a)-len(b),bool)])
        centers={int(c):[] for c in cells}
        for j in focus:
            fc=pts[idx[off[j]:off[j+1]]].mean(0)
            if a[j] in centers:centers[a[j]].append(fc)
            if j<n and b[j] in centers:centers[b[j]].append(fc)
        slender=[]
        for j in faces:
            vs=pts[idx[off[j]:off[j+1]]];fc=vs.mean(0)
            vec=np.cross(vs,np.roll(vs,1,axis=0)).sum(0)
            c=min((a[j],b[j]),key=lambda c:abs(np.dot(np.mean(centers[c],axis=0)-fc,vec)))
            slender.append(c)
        bad=np.union1d(bad,slender)
    nc=int(max(b.max(),a.max()))+1
    ids=np.arange(nc,dtype=np.int32)
    mask=np.zeros(nc,bool);mask[bad]=True
    fi=np.where(mask[a[:n]]|mask[b])[0]
    pairs={}
    for j in fi:
        v=pts[idx[off[j]:off[j+1]]]
        area=np.linalg.norm(np.cross(v,np.roll(v,1,axis=0)).sum(0))*.5
        for x,y in [(a[j],b[j]),(b[j],a[j])]:
            if mask[x]:pairs.setdefault(int(x),[]).append((area,int(y)))
    for c in sorted(bad):
        choices=[(area,t) for area,t in pairs[c] if not mask[t]]
        if not choices: continue
        ids[c]=max(choices)[1]
    if alternative:
        problem=(alternative/'sets/lowQualityTetFaces').read_text()
        bad_faces=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',problem)[1],sep=' ',dtype='i4')
        merged=read(alternative/'owner')[0];inside=read(alternative/'neighbour')[0]
        around=np.union1d(merged[bad_faces],inside[bad_faces[bad_faces<len(inside)]])
        current=np.unique(ids,return_inverse=True)[1].ravel()
        suspect=bad[np.isin(current[bad],around)]
        for c in suspect:
            choices=[(area,t) for area,t in pairs[c] if not mask[t] and t!=ids[c]]
            if choices:
                print('Alternate neighbour',c,ids[c],max(choices)[1])
                ids[c]=max(choices)[1]
    print('Merged',sum(ids!=np.arange(nc)),'out of',len(bad))
    _,ids=np.unique(ids,return_inverse=True)
    ids=ids.astype('i4').ravel()
    own=ids[a];nbr=ids[b]
    flip=np.zeros(len(a),bool);flip[:n]=own[:n]>nbr
    lo=np.minimum(own[:n],nbr);hi=np.maximum(own[:n],nbr)
    use=np.where(lo!=hi)[0]
    use=use[np.argsort(lo[use].astype('i8')*nc+hi[use],kind='stable')]
    order=np.r_[use,np.arange(n,len(a))]
    a2=np.r_[lo[use],own[n:]]
    b2=hi[use]
    ix2,f2=remap_faces(order,flip,off,idx)
    if len(np.unique(f2))!=len(pts):raise ValueError('Dangling point')
    dst.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(src/'points',dst/'points')
    boundary=(src/'boundary').read_text()
    boundary=re.sub(r'(startFace\s+)(\d+)',lambda x:x[1]+str(int(x[2])-(n-len(use))),boundary)
    (dst/'boundary').write_text(boundary,encoding='ascii',newline='\n')
    for name,lists in [('owner',[a2]),('neighbour',[b2]),('faces',[ix2,f2])]:
        raw=(src/name).read_bytes()
        start=re.search(rb'\n\d+\n\(',raw).start()
        header=re.sub(rb'    note\s+.*?;\n',b'',raw[:start])
        with (dst/name).open('wb') as fp:
            fp.write(header)
            for arr in lists:
                fp.write(('\n%d\n('%len(arr)).encode())
                fp.write(arr.astype('<i4',copy=False).tobytes())
                fp.write(b')')
            fp.write(b'\n')
if __name__=='__main__':
    join(Path(sys.argv[1]),Path(sys.argv[2]),'--weights' in sys.argv,Path(sys.argv[sys.argv.index('--alt')+1]) if '--alt' in sys.argv else None)
