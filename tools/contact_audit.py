"""Locate cells before any tire-contact treatment."""
from mesh_audit import read
from pathlib import Path
import numpy as np
import re,sys,json
def locate(case):
    root=Path(case)
    src=root/'constant/polyMesh'
    p=src/'sets/underdeterminedCells'
    labels=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',p.read_text())[1],sep=' ',dtype='i4')
    owner=read(src/'owner')[0];neigh=read(src/'neighbour')[0]
    off,pos=read(src/'faces');idx=read(src/'faces',off=pos)[0];pts=read(src/'points',True)[0].reshape((-1,3))
    hit=np.zeros(max(owner.max(),neigh.max())+1, bool)
    hit[labels]=True
    faces=np.r_[np.where(hit[owner])[0],np.where(hit[neigh])[0]]
    p=pts[np.unique(np.concatenate([idx[off[f]:off[f+1]] for f in faces]))]
    print('Count:',len(labels),'bounds:',p.min(0),p.max(0))
    wheels=json.loads((root/'geometry.json').read_text())['wheels']
    contact=np.zeros(len(p),bool)
    for w in wheels.values():
        x,y,_=w['center_m']
        contact|=(np.abs(p[:,0]-x)<.235)&(np.abs(p[:,1]-y)<.17)&(p[:,2]<.065)
    print('Outside contact:',int((~contact).sum()))
    if not contact.all():return False
    return True
if __name__=='__main__':
    sys.exit(0 if locate(sys.argv[1]) else 1)
