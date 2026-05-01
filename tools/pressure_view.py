"""Render the actual CFD boundary triangles with a depth buffer and Cp colours."""
from pathlib import Path
import numpy as np
import os,sys,json
sys.path.insert(0,str(Path(os.environ['LOCALAPPDATA'])/'AeroTunnel/post-libs'))
from numba import njit
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from matplotlib import colormaps
from analyze_cayman import triangles
ROOT=Path(__file__).resolve().parents[1]

@njit(cache=True)
def paint(xyz,idx,colors,buff,z):
    h,w=z.shape
    for tri in idx:
        i,j,k=tri
        a,b,c=xyz[i],xyz[j],xyz[k]
        bx,by,bz=b-a
        cx,cy,cz=c-a
        det=bx*cy-by*cx
        if abs(det)<1e-8:continue
        for y in range(max(0,int(min(a[1],b[1],c[1]))),min(h,int(max(a[1],b[1],c[1]))+1)):
            for x in range(max(0,int(min(a[0],b[0],c[0]))),min(w,int(max(a[0],b[0],c[0]))+1)):
                dx=x-a[0];dy=y-a[1]
                l=(dx*cy-dy*cx)/det; m=(dy*bx-dx*by)/det
                if l<0 or m<0 or l+m>1:continue
                dep=a[2]+bz*l+cz*m
                if dep<z[y,x]:continue
                z[y,x]=dep
                for n in range(3):
                    buff[y,x,n]=min(255,max(0,(1-l-m)*colors[i,n]+l*colors[j,n]+m*colors[k,n]))

def unit(v):return v/np.linalg.norm(v,axis=-1,keepdims=True).clip(1.e-10)
def font(size,bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/msyh"+('bd' if bold else '')+".ttc",size)

def draw(case,out):
    m=json.loads((out/'summary.json').read_text())
    p,t,press=triangles(next((case/'VTK').rglob('boundary.vtp')),'p')
    normals=np.zeros_like(p)
    cross=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]])
    for a in t.T:np.add.at(normals,a,cross)
    normals=unit(normals)
    normals*=np.sign(np.sum(normals*(p-[0,0,.55]))) or 1
    w,h=1620,940
    S=2
    img=Image.new('RGB',(w,h),'#f4f7f9')
    bg=np.array(img.resize((w*S,h*S)))
    eye=unit(np.array([-1.0,-1.55,.86]))
    right=unit(np.cross([0,0,1],eye))
    up=np.cross(eye,right)
    matrix=np.vstack((right,-up,eye)).T
    xyz=p@matrix
    scale=min(1215/np.ptp(xyz[:,0]),630/np.ptp(xyz[:,1]))
    offset=np.array([710,470,0])-.5*(xyz.max(0)+xyz.min(0))*scale
    coords=(xyz*scale+offset)*S
    dep=np.full((h*S,w*S),-1.e6,dtype='f')
    floor=p.copy();floor[:,2]=0
    shadow=(floor@matrix*scale+offset)*S
    paint(shadow,t,np.zeros((len(p),3)),bg,dep)
    mask=Image.fromarray(((dep>-1.e5)*94).astype(np.uint8)).filter(ImageFilter.GaussianBlur(23*S))
    bg=np.array(Image.composite(Image.new("RGB",mask.size,"#506675"),img.resize(mask.size),mask))
    dep.fill(-1.e6)
    ramp=colormaps['RdBu_r']
    colors=ramp(np.clip((press/450+1.5)/2.5,0,1))[:,:3]
    intensity=.68+.27*np.clip(normals@unit(np.array([-.4,-.25,1.])),0,1)+.07*np.abs(normals@eye)
    paint(coords,t,colors*intensity[:,None]*255,bg,dep)
    image=Image.fromarray(bg).resize((w,h),Image.Resampling.LANCZOS)
    pen=ImageDraw.Draw(image)
    ink='#142c41'; mute='#546a79'
    pen.text((66,37),'2011  Cayman S    /    表面压力系数',font=font(42,True),fill=ink)
    pen.text((66,109),f'108 km/h     ·     0° 偏航     ·     {m["cells"]:,} 个单元     ·     第 {m["step_window"][1]} 步',font=font(24),fill=mute)
    pen.text((1538, 50),'XUN  /  AERO TUNNEL',font=font(24,True),fill='#00716f',anchor='ra')
    pen.text((1538,104),'模型试算   ·   未经实车验证',font=font(22),fill='#92530e',anchor='ra')
    pen.text((1440,195),'Cp',font=font(26,True),fill=ink,anchor='ma')
    for i in range(501):
        color=tuple((np.array(ramp(1-i/500.)[:3])*255).astype(int))
        pen.line((1427,248+i,1453,248+i),fill=color)
    for j in range(6):
        pen.text((1472,248+j*100),f'{1-.5*j:.1f}',font=font(20),fill=ink,anchor='lm')
    pen.line((65,835,1555,835),fill='#bacbd3',width=2)
    pen.text((66,866),'车头朝左下方。颜色取自表面运动学压力，按出口参考压力与来流动压换算。色标两端截断。',font=font(22),fill=mute)
    image.save(out/'pressure.png')
if __name__=='__main__':
    tag=sys.argv[1]
    draw(ROOT/'work'/tag,ROOT/'results'/tag)
