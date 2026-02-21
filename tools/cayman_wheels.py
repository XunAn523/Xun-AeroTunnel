"""Create closed, axisymmetric Cayman S tyre proxies for a stationary mesh.
Use only on the separate pilot assembly. No geometry-derived area is assumed.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1]


def make_wheel(wheel, cfg):
    radius, width = wheel["radius_m"],wheel["width_m"]
    center = np.array(wheel["center_m"])
    blend = 0.021
    t = np.linspace(0,np.pi/2,10)
    side = radius-blend+blend*np.sin(t)
    shoulder = width/2-blend+blend*np.cos(t)
    section=np.column_stack((np.r_[0,side,side[::-1],0],
                             np.r_[-width/2,-shoulder,shoulder[::-1],width/2]))
    tyre=trimesh.creation.revolve(section,sections=144)
    tyre.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
    tyre.apply_translation(center)
    if not tyre.is_volume or not np.allclose(tyre.extents,[radius*2,width,radius*2]):
        raise ValueError("Invalid tyre surface")
    overlap=cfg["road"]["nominal_tire_ground_overlap_m"]
    if not np.isclose(tyre.bounds[0,2],-overlap):
        raise ValueError("Wheel clearance mismatch")
    speed=cfg["flow"]["speed_mps"]
    omega=speed/center[2]
    axis=np.array(cfg["road"]["axis"])
    velocity=np.cross(omega*axis,[0,0,-center[2]])
    if not np.allclose(velocity,[speed,0,0]):
        raise ValueError("Incorrect contact velocity")
    return tyre,omega


def main(out):
    cfg=json.loads((ROOT/"examples/cayman_987_2_A0.json").read_text(encoding="utf8"))
    out.mkdir(parents=True,exist_ok=False)
    for wheel in cfg["wheels"]:
        tyre, omega = make_wheel(wheel,cfg)
        tyre.export(out / wheel["file"])
        print(wheel["file"],len(tyre.faces),"triangles",round(omega,5),"rad/s")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path)
    main(p.parse_args().out)
