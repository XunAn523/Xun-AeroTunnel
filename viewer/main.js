import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {assemblyPreview,detailView} from './live-assembly.js';
import {flowTrails} from './trails.js';
import {software} from './software.js';
import {$,text as set,data,m,array,scales,initialize,indicators,counts,chooseFlows} from './dashboard.js';
initialize();
const roadKmh=+(3.6*(m.speed_mps||30)).toFixed(1);
const stage=$('stage'),V=T.Vector3;
function geom(d){
  let g=new T.BufferGeometry(), xyz=Float32Array.from(array(d.x,Int16Array),v=>v/10000);
  g.setAttribute('position',new T.BufferAttribute(xyz,3));
  g.setIndex(new T.BufferAttribute(array(d.i,Uint32Array),1));g.computeVertexNormals();return g;
}
const stops=Object.fromEntries(Object.entries(scales).map(([k,a])=>[k,a.map(h=>new T.Color(h))]));
function ramp(type,x) {
  const list=stops[type],t=Math.min(.99999,Math.max(0,x))*(list.length-1),i=Math.floor(t);
  return list[i].clone().lerp(list[i+1],t-i);
}
let mode=m.preview?'mesh':'cp',selected='home',spin=false;
function boot(){
  const ren=new T.WebGLRenderer({alpha:true,antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});
  ren.toneMapping=T.NeutralToneMapping;ren.toneMappingExposure=.9;
  ren.setPixelRatio(Math.min(devicePixelRatio,1.75));stage.appendChild(ren.domElement);
  const scene=new T.Scene(),cam=new T.PerspectiveCamera(34,1,.035,100);
  cam.up.set(0,0,1);cam.position.set(-4.9,-5.4,2.7);
  const control=new OrbitControls(cam,ren.domElement);
  control.target.set(0,0,.58);control.enableDamping=true;control.dampingFactor=.13;
  control.minDistance=1.05;control.maxDistance=22;control.autoRotateSpeed=1.2;control.zoomSpeed=.95;control.update();

  const key=new T.DirectionalLight(0xfffefa,1.05);key.position.set(-3,-5,7);scene.add(key);
  scene.add(new T.HemisphereLight(0xfffdfa,0xc7d5ed,2.1));
  let surface=geom(data.wall),cp=m.preview?new Float32Array(surface.attributes.position.count):array(data.wall.cp),colors=new Float32Array(cp.length*3);
  cp.forEach((v,i)=>ramp('cp',(v+1.5)/2.5).toArray(colors,3*i));
  surface.setAttribute('color',new T.BufferAttribute(colors,3));

  const cpMat=new T.MeshBasicMaterial({vertexColors:true,toneMapped:false,side:T.DoubleSide});
  const wall=new T.Mesh(surface,cpMat);
  const edges=new T.BufferGeometry();
  edges.setAttribute('position',surface.getAttribute('position'));
  edges.setIndex(new T.BufferAttribute(array(data.wall.edges,Uint32Array),1));
  const wire=new T.LineSegments(edges,new T.LineBasicMaterial({color:0x34496a,toneMapped:false,transparent:true,opacity:.8}));
  const dark=new T.MeshLambertMaterial({color:0xe0e4e9,toneMapped:false,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});
  const original=new T.Group();original.add(wall,wire);scene.add(original);
  if(m.preview&&m.outline?.length){
    const marks=new T.BufferGeometry();
    marks.setAttribute('position',new T.Float32BufferAttribute(m.outline.flat(2),3));
    const feature=new T.LineSegments(marks,new T.LineDashedMaterial({color:0xf48322,toneMapped:false,dashSize:.034,gapSize:.017,transparent:true}));
    feature.computeLineDistances();feature.renderOrder=3;original.add(feature);
  }
  const floor=new T.Group(),grid=new T.GridHelper(24,48,0x959083,0xb3ab9f);
  grid.rotation.x=Math.PI/2;grid.material.transparent=true;grid.material.opacity=.255;
  const shade=document.createElement('canvas');shade.width=shade.height=256;
  const ctx=shade.getContext('2d'), grad=ctx.createRadialGradient(128,128,28,128,128,128);
  grad.addColorStop(0,'#4b4c4758');grad.addColorStop(.63,'#57544f2f');grad.addColorStop(1,'#4d4c4b00');
  ctx.fillStyle=grad;ctx.fillRect(0,0,256,256);
  const tex=new T.CanvasTexture(shade);
  function shadow(x,y,w,h,z){
    let p=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map:tex,transparent:true,depthWrite:false}));
    p.position.set(x,y,z);floor.add(p);
  }
  shadow(0,0,6.18,2.94,.002);
  for(let [x,y] of [[-1.2075,.743],[-1.2075,-.743],[1.2075,.764],[1.2075,-.764]])shadow(x,y,.82,.53,.004);
  floor.add(grid);scene.add(floor);
  const dimensions=new T.Group();
  function measure(a,b,label){
    const p=new V(...a),q=new V(...b),delta=q.clone().sub(p),d=delta.clone().normalize();
    for(let [o,k] of [[p,1],[q,-1]])dimensions.add(new T.ArrowHelper(d.clone().multiplyScalar(k),o,delta.length(),0x3a4e75,.08,.04));
    const c=document.createElement('canvas');c.width=384;c.height=78;
    const cx=c.getContext('2d');cx.fillStyle='#fffcf6f2';cx.fillRect(0,0,c.width,c.height);
    cx.font='bold 39px Microsoft YaHei, sans-serif';cx.fillStyle='#344b7d';cx.textAlign='center';cx.fillText(label,192,54);
    const tx=new T.CanvasTexture(c);tx.colorSpace=T.SRGBColorSpace;
    const sprite=new T.Sprite(new T.SpriteMaterial({map:tx,depthTest:false,transparent:true}));
    sprite.position.copy(p.addScaledVector(delta,.5));sprite.scale.set(.88,.179,1);sprite.renderOrder=10;dimensions.add(sprite);
  }
  measure([-2.23,-1.26,.045],[2.117,-1.26,.045],'车长 4347 mm');
  measure([-1.2075,-1.02,.35],[1.2075,-1.02,.35],'轴距 2415 mm');
  measure([-2.28,.94,.01],[-2.28,.94,1.316],'车高 1306 mm');
  measure([-2.44,-.9005,.13],[-2.44,.9005,.13],'车宽 1801 mm');
  scene.add(dimensions);

  const paths=new T.Group(),flowList=[],visible=[];
  const markersCount=data.lines.length+data.low.length;
  scene.add(paths);
  for(const [isLow,items] of [[false,data.lines],[true,data.low]])for(const [idx,series] of items.entries()){
    const a=array(series),points=[],rgb=[];
    for(let i=0;i<a.length;i+=4){
      let pt=new V(a[i],a[i+1],a[i+2]);
      points.push(pt);rgb.push(...ramp('speed',a[i+3]/(1.5*(m.speed_mps||30))).toArray());
    }
    let g=new T.BufferGeometry().setFromPoints(points);
    g.setAttribute('color',new T.Float32BufferAttribute(rgb,3));
    let line=new T.Line(g,new T.LineBasicMaterial({vertexColors:true,toneMapped:false,transparent:true,opacity:isLow?.84:.53,depthWrite:false}));
    paths.add(line);flowList.push({samples:a,line,isLow,idx});
  }
  $('density').max=markersCount;
  const trails=flowTrails(flowList,m.speed_mps||30,ren.getPixelRatio());
  scene.add(trails.points);
  let maxFps=60,lastFrame=-100;
  // Live parts always start from the stock body, including when this frame
  // originally displayed a solved or sealed assembly with parts fused into it.
  const assembly=new T.Group(),partMeshes=new Map();
  scene.add(assembly);assembly.visible=false;
  const paint=new T.MeshLambertMaterial({color:0xc2cdd6,side:T.DoubleSide});
  const accent=new T.MeshLambertMaterial({color:0xff751c,emissive:0x662603,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});
  const outline=new T.LineBasicMaterial({color:0x8d390d,transparent:true,opacity:.86});
  const planes=Array.from({length:6},()=>new T.Plane());
  const other=accent.clone();other.color.setHex(0x179f9c);other.emissive.setHex(0x033d42);
  let press;
  stage.addEventListener('pointerdown',e=>{press=[e.clientX,e.clientY]});
  stage.addEventListener('pointerup',e=>{
    if(!assembly.visible||!press||Math.hypot(e.clientX-press[0],e.clientY-press[1])>4)return;
    const b=stage.getBoundingClientRect();
    ray.setFromCamera(new T.Vector2(2*(e.clientX-b.left)/b.width-1,1-2*(e.clientY-b.top)/b.height),cam);
    const hit=ray.intersectObjects([...partMeshes.values(),body].filter(Boolean),false)[0];
    if(hit&&e.shiftKey&&hit.object===body)window.parent.mountDraftPoint?.(hit.point.toArray());
    else if(hit?.object.userData.partKey)window.parent.selectDraftPart?.(hit.object.userData.partKey)
  });
  let body;
  function renderAssembly(model){
    const live=!!model;
    assembly.visible=live;grid.material.opacity=live?.085:.255;
    pointer=null;$('tip').style.display='none';
    if(live){
      const {stock,pieces,cut}=model;
      if(!body){
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.BufferAttribute(stock.xyz,3));
        g.setIndex(new T.BufferAttribute(stock.index,1));g.computeVertexNormals();
        body=new T.Mesh(g,paint);assembly.add(body);
      }
      // Discard only the volume under the ramp; do not modify the stock mesh.
      if(cut){
        const [x0,x1,r,z,m]=cut;
        planes[0].setComponents(-1,0,0,x0);planes[1].setComponents(1,0,0,-x1);
        planes[2].setComponents(0,1,0,-r);planes[3].setComponents(0,-1,0,-r);
        planes[4].setComponents(0,0,-1,.09);planes[5].setComponents(-m,0,1,m*x0-z).normalize();
      }
      if(!!cut!==!!paint.clippingPlanes){
        ren.localClippingEnabled=!!cut;paint.clipIntersection=true;
        paint.clippingPlanes=cut?planes:null;paint.needsUpdate=true;
      }
      for(const [name,mesh] of partMeshes){
        if(mesh.geometry.attributes.position.array===pieces[name])continue;
        mesh.traverse(item=>item.geometry.dispose());
        assembly.remove(mesh);partMeshes.delete(name);
      }
      for(const [name,vertices] of Object.entries(pieces)){
        const material=model.selected&&model.selected!==name?other:accent;
        if(partMeshes.has(name)){partMeshes.get(name).material=material;continue}
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.BufferAttribute(vertices,3));g.computeVertexNormals();
        const part=new T.Mesh(g,material);part.userData.partKey=name;
        part.add(new T.LineSegments(new T.EdgesGeometry(g,16),outline));
        partMeshes.set(name,part);assembly.add(part);
      }
    }
    update();
  }
  function update(){
    original.visible=!assembly.visible;
    if(assembly.visible){
      paths.visible=dimensions.visible=false;trails.show(0,0,false);
      invalidate();return;
    }
    wire.visible=mode==='mesh';wall.material=wire.visible?dark:cpMat;
    const [upper,low]=counts();
    visible.length=0;
    for (let track of flowList){
      track.line.visible=track.idx<(track.isLow?low:upper);
      track.line.material.opacity=$('motion').checked?(track.isLow?.42:.22):(track.isLow?.84:.53);
      if(track.line.visible)visible.push(track);
    }
    paths.visible=visible.length>0;
    trails.show(upper,low,$('motion').checked);
    dimensions.visible=$('measure').checked;
    indicators(mode,selected);
    set('caption',selected==='base'?'底盘气流　·　车头朝左':roadKmh+' km/h　·　0° 偏航　·　移动地面');
    invalidate();
  }
  for(let key of ['flow','lowFlow','motion','density','floor','measure'])$(key).oninput=update;
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;update()});
  $('measure').oninput=()=>{view(selected||'home',false)};
  const views={home:[-.79,-1.16,.445],front:[-1,0,.045],rear:[1,0,.045],side:[0,-1,.006],top:[0,-.0001,1],base:[0,-.09,-1]};
  function stopSpin(){spin=control.autoRotate=false;$('spin').classList.remove('active')}
  let station=null;
  function view(k,switchPaths=true){
    stopSpin();selected=k;
    if(switchPaths)chooseFlows(k);
    station=null;$('stationGuide').hidden=true;
    control.enableDamping=false;control.update();control.enableDamping=true;
    control.target.set(-.065,0,k==='base'?.20:.63);
    const r=(k==='front'||k==='rear'?2.52:k==='home'?3.52:3.67);
    const width=(k==='front'||k==='rear'?2.95:k==='home'?5.69:5.51);
    const distance=Math.max(r,width/cam.aspect)*($('measure').checked?1.25:1)*.5/Math.tan(cam.fov*Math.PI/360);
    cam.position.copy(control.target).addScaledVector(new V(...views[k]).normalize(),distance);
    control.update();update()
  }
  function guide(){
    const e=$('stationGuide');
    if(assembly.visible||station===null||selected!=='base'){e.hidden=true;return}
    const sample=m.underbody.stations[station],x=sample.x_m;
    const endpoints=[-.5,.5].map(y=>new V(x,y,.003).project(cam));
    const px=(endpoints[0].x+1)*stage.clientWidth/2;
    const yy=endpoints.map(p=>(1-p.y)*stage.clientHeight/2);
    e.hidden=false;e.style.left=px+'px';e.style.top=Math.min(...yy)+'px';e.style.height=Math.abs(yy[0]-yy[1])+'px';
    e.querySelector('b').textContent='X '+x.toFixed(1)+' m  ·  '+sample.mean_speed_mps.toFixed(2)+' m/s';
  }
  window.addEventListener('stationselect',ev=>{
    view('base');station=ev.detail;invalidate()
  });
  document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>view(b.dataset.view));
  stage.ondblclick=()=>view('home');
  $('spin').onclick=()=>{station=null;spin=!spin;control.autoRotate=spin;$('spin').classList.toggle('active',spin);invalidate()};
  control.addEventListener('start',()=>{stopSpin();station=null;$('stationGuide').hidden=true;selected='';indicators(mode,selected);set('caption',roadKmh+' km/h　·　0° 偏航　·　移动地面')});
  $('full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('viewport').requestFullscreen()}catch{$('full').title='浏览器不支持全屏'}};
  document.addEventListener('fullscreenchange',()=>{$('full').title=document.fullscreenElement?'退出全屏':'全屏'});
  $('save').onclick=()=>{
    const dst=document.createElement('canvas'),src=ren.domElement;
    dst.width=src.width;dst.height=src.height;
    const c=dst.getContext('2d');c.fillStyle='#faf8f4';c.fillRect(0,0,dst.width,dst.height);c.drawImage(src,0,0);
    c.font='bold '+Math.round(18*ren.getPixelRatio())+'px Microsoft YaHei';c.fillStyle='#355174';
    c.fillText((m.vehicle_name||new URLSearchParams(location.search).get('label')||'2011 Cayman S')+'   /   '+(assembly.visible?'装配草稿 · 未计算':(mode==='cp'?(pressureSpan?'ΔCp B − A':'Cp'):'Surface Mesh')+'   /   '+roadKmh+' km/h   ·   试算'),25,43);
    const a=document.createElement('a');a.download='XunAero-'+(assembly.visible?'draft':mode)+'.png';a.href=dst.toDataURL();a.click()
  };
  let pointer=null;
  stage.onpointermove=e=>{if(assembly.visible||mode!='cp'||e.buttons){$('tip').style.display='none';return}
    const b=stage.getBoundingClientRect();pointer=[e.clientX-b.x,e.clientY-b.y];invalidate()};
  stage.onpointerleave=()=>{pointer=null;$('tip').style.display='none'};
  let ray=new T.Raycaster();
  function probe(){
    const [x,y]=pointer;pointer=null;
    ray.setFromCamera(new T.Vector2(2*x/stage.clientWidth-1,1-2*y/stage.clientHeight),cam);
    const h=ray.intersectObject(wall,false)[0];const tip=$('tip');tip.style.display=h?'block':'none';
    if(h){
      const {a,b,c}=h.face,weights=h.barycoord||new V(1/3,1/3,1/3);
      const v=cp[a]*weights.x+cp[b]*weights.y+cp[c]*weights.z;
      tip.style.left=Math.min(stage.clientWidth-172,x+14)+'px';tip.style.top=y+10+'px';
      tip.textContent=!Number.isFinite(v)?'未匹配':(pressureSpan?'ΔCp ':'Cp ')+v.toFixed(3)+'  /  '+((m.dynamic_pressure_Pa??540)*v).toFixed(0)+' Pa';
    }
  }
  let pending=false,damping=false;
  function invalidate(){if(!pending){requestAnimationFrame(draw);pending=true}}
  function draw(t){
    pending=false;
    // Reproject only during orbit motion. Repeated geometry/flow redraws
    // should leave even the stored camera coordinates unchanged.
    if(spin||damping){damping=false;control.update()}
    floor.visible=$('floor').checked&&cam.position.z>0;
    if(trails.points.visible){
      if(!damping&&!spin&&!pointer&&t-lastFrame<1000/maxFps-1){invalidate();return}
      lastFrame=t;trails.frame(t,Number($('playback')?.value)||1);
    }
    if(pointer&&!assembly.visible&&mode=='cp')probe();
    ren.render(scene,cam);guide();if(spin||trails.points.visible)invalidate();
  }
  control.addEventListener('change',()=>{damping=true;invalidate()});
  function resize(){
    if(!stage.clientWidth||!stage.clientHeight)return;
    const previous=cam.aspect;cam.aspect=stage.clientWidth/stage.clientHeight;cam.updateProjectionMatrix();
    if(previous!==cam.aspect){
      const ratio=Math.max(3.52,5.69/cam.aspect)/Math.max(3.52,5.69/previous);
      cam.position.sub(control.target).multiplyScalar(ratio).add(control.target);control.update();
    }
    ren.setSize(stage.clientWidth,stage.clientHeight);invalidate()}
  const rawCp=cp,grey=new T.Color('#a5abb2');
  let pressureSpan=0;
  function difference(values,span){
    if(values&&values.length!==rawCp.length)throw Error('压力网格版本不一致');
    if(wall.geometry!==surface)wall.geometry.dispose();
    wall.geometry=surface;cp=rawCp;pressureSpan=values?span:0;
    if(values){
      const flat=surface.toNonIndexed(),buf=flat.attributes.color.array,idx=surface.index.array;
      cp=new Float32Array(idx.length);
      for(let i=0;i<idx.length;i+=3){
        const ok=Number.isFinite(values[idx[i]]+values[idx[i+1]]+values[idx[i+2]]);
        for(let j=i;j<i+3;j++){
          const v=cp[j]=ok?values[idx[j]]:NaN;
          (ok?ramp('cp',.6+v/span*(v<0?.6:.4)):grey).toArray(buf,3*j)
        }
      }
      wall.geometry=flat
    }
    $('tip').style.display='none';invalidate()
  }
  window.tunnel={difference,renderAssembly,airflow:()=>({...trails.info(),maxFps}),budget:fps=>{maxFps=fps===30?30:60},
    framePart:({target,direction,width,height})=>{
      const dist=Math.max(height,width/cam.aspect)*.5/Math.tan(cam.fov*Math.PI/360);
      const eye=new V(...direction).normalize().multiplyScalar(dist).add(new V(...target));
      return {target,position:eye.toArray()};
    },
    camera:()=>({position:cam.position.toArray(),target:control.target.toArray(),spin}),
    setCamera:({position,target})=>{if(!position)return;control.enableDamping=false;cam.position.fromArray(position);control.target.fromArray(target);control.update();control.enableDamping=true;invalidate()},
    capture:()=>{ren.render(scene,cam);return ren.domElement.toDataURL()}
  };
  new ResizeObserver(resize).observe(stage);resize();view('home');update();$('status').hidden=true;
}

try{
  if(document.createElement('canvas').getContext('webgl2'))boot();else software()
}catch(e){
  console.error(e);software()
}

// The same fitted triangle data feeds both renderers.
let buildDraft,lastModel;
window.tunnel.detailCamera=name=>{
  const vertices=lastModel?.pieces[name];
  return vertices?window.tunnel.framePart(detailView(name,vertices)):null;
};
window.tunnel.prepareAssembly=(wall,fixed)=>{buildDraft=assemblyPreview(wall,fixed)};
window.tunnel.setAssembly=(parts,selected)=>{
  const geometry=parts?buildDraft(parts):null;
  if(geometry)geometry.selected=selected;
  lastModel=geometry;
  window.tunnel.renderAssembly(geometry);
  if(!geometry)return null;
  return {parts:Object.keys(geometry.pieces),warnings:geometry.warnings};
};
