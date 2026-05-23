"""Inspect a local glTF car assembly without running model scripts.
Creates unscaled, colour-by-material views to check generation, axles and orientation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
import trimesh
from PIL import Image, ImageDraw


def inspect(file, out):
    raw = file.read_bytes()
    if raw[:4] != b"glTF" or len(raw) != struct.unpack_from("<I",raw,8)[0]:
        raise ValueError("Expected a complete GLB")
    doc = json.loads(raw[20:20+struct.unpack_from("<I", raw, 12)[0]])
    if any("uri" in row and not row["uri"].startswith("data:")
           for row in doc.get("buffers", [])+doc.get("images", [])):
        raise ValueError("GLB has external dependencies")
    scene = trimesh.load_scene(file, process=False, skip_materials=True)
    pieces = [m for m in scene.dump() if isinstance(m, trimesh.Trimesh)]
    report = dict(sha256=hashlib.sha256(raw).hexdigest(), asset=doc["asset"],
                  bounds=scene.bounds.tolist(), mesh_count=len(pieces), parts=[])
    for i,m in enumerate(pieces):
        report["parts"].append(dict(index=i,name=m.metadata.get("name"),triangles=len(m.faces),
                                    bounds=m.bounds.tolist()))
    out.mkdir(exist_ok=True, parents=True)
    (out/"inspection.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
    print(report["asset"],scene.bounds,len(pieces))
    mesh=trimesh.util.concatenate(pieces)
    verts=np.asarray(mesh.vertices)-mesh.bounds.mean(0)
    if not np.isfinite(verts).all():
        raise ValueError("Non-finite vertices")
    longitudinal=int(np.argmax(mesh.extents))
    vertical=int(np.argmin(mesh.extents))
    lateral=3-longitudinal-vertical
    xyz=verts[:,[longitudinal,lateral,vertical]]
    normals=mesh.face_normals[:,[longitudinal,lateral,vertical]]
    ids=np.concatenate([np.full(len(m.faces),i) for i,m in enumerate(pieces)])
    for view,axes,side in [('endA',(1,2,0),1),('endB',(1,2,0),-1),('profile',(0,2,1),1),('plan',(0,1,2),1)]:
        x,y,z=axes
        scale=1100/np.ptp(xyz[:,x])
        h=round(np.ptp(xyz[:,y])*scale)+40
        xy=xyz[:,[x,y]]*[scale*side,-scale]+[570,h/2]
        depths=xyz[:,z]*side
        order=np.argsort(depths[mesh.faces].mean(axis=1))
        light=np.abs(normals[:,[x,y,z]]@np.array([-.29*side,.64,.71*side]))
        palette=np.array([[171,194,206],[197,137,85],[105,130,145],[126,161,165],
                          [219,201,159],[118,142,164],[175,176,183]])
        clr=(palette[ids%len(palette)]*(.26+.74*light[:,None])).clip(0,255).astype('uint8')
        canvas=Image.new("RGB",(1140,h),(241,245,248))
        draw=ImageDraw.Draw(canvas)
        for j in order:
            draw.polygon(xy[mesh.faces[j]].flatten().tolist(),fill=tuple(clr[j]))
        canvas.save(out/(view+".png"))
    print("Inspection only - original units, automatic axes, artificial colours.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("file",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    inspect(a.file,a.out)
