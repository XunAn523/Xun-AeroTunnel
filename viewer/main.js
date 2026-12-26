import {fitSurface,surfaceSize} from './framing.js';
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {assemblyPreview,detailView} from './live-assembly.js';
import {pressureSurface,frameStats,assemblyPicker} from './gpu-surface.js';
import {roadScene} from './road-scene.js';
import {fieldView} from './gpu-volume.js';
import {streamMesh} from './gpu-streams.js';
import {flowTrails} from './trails.js';
import {software} from './software.js';
import {$,text as set,data,m,array,scales,initialize,indicators,counts,chooseFlows,pressureProbe,sceneCondition} from './dashboard.js';
initialize();
const stage=$('stage'),V=T.Vector3;
function geom(d){
  let g=new T.BufferGeometry(), xyz=Float32Array.from(array(d.x,Int16Array),v=>v/10000);
  g.setAttribute('position',new T.BufferAttribute(xyz,3));
  g.setIndex(new T.BufferAttribute(array(d.i,Uint32Array),1));g.computeVertexNormals();return g;
}
const stops=Object.fromEntries(Object.entries(scales).map(([k,a])=>[k,a.map(h=>new T.Color(h))]));
let mode=m.preview?'mesh':'cp',selected='home',spin=false;
function boot(){
  const ren=new T.WebGLRenderer({alpha:true,antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});
  ren.toneMapping=T.NeutralToneMapping;ren.toneMappingExposure=.9;
  ren.setPixelRatio(Math.min(devicePixelRatio,1.75));stage.appendChild(ren.domElement);
  const scene=new T.Scene(),cam=new T.PerspectiveCamera(34,1,.035,100);
  cam.up.set(0,0,1);cam.position.set(-4.9,-5.4,2.7);
  const control=new OrbitControls(cam,ren.domElement);
  control.target.set(0,0,.58);control.enableDamping=true;control.dampingFactor=.13;
  control.minDistance=.45;control.maxDistance=120;control.autoRotateSpeed=1.2;control.zoomSpeed=.95;control.update();

  const key=new T.DirectionalLight(0xfffefa,1.05);key.position.set(-3,-5,7);scene.add(key);
  scene.add(new T.HemisphereLight(0xfffdfa,0xc7d5ed,2.1));
  const surface=geom(data.wall),cp=m.preview?new Float32Array(surface.attributes.position.count):array(data.wall.cp);
  const wall=new T.Mesh(surface,null),stats=frameStats(ren);
  const paintCp=pressureSurface(ren,wall,cam,cp,stops.cp),cpMat=paintCp.mat;
  wall.material=cpMat;
  const field=fieldView(scene,ren,invalidate,m.preview,stage,cam,surface);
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
  const size=surfaceSize(surface.attributes.position.array,1,m);
  const {x0,x1,y0,y1,z0,z1,width,length,wheelbase,labels}=size;
  shadow((x0+x1)/2,(y0+y1)/2,length*1.38,width*1.55,.002);
  if(wheelbase)for(const x of [-wheelbase/2,wheelbase/2])for(const y of [y0+width*.09,y1-width*.09]){
    shadow(x,y,width*.44,width*.29,.004)
  }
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
  const offset=width*.15;
  measure([x0,y0-offset,.045],[x1,y0-offset,.045],labels[0]+' mm');
  measure([x0-offset,y0,.13],[x0-offset,y1,.13],'网格'+labels[1]+' mm');
  measure([x0-.06,y1+.05,z0],[x0-.06,y1+.05,z1],'网格'+labels[2]+' mm');
  if(wheelbase)measure([-wheelbase/2,y0-.11,.35],[wheelbase/2,y0-.11,.35],labels[3]+' mm');
  scene.add(dimensions);

  const flowList=[];
  for(const [isLow,items] of [[false,data.lines],[true,data.low]])for(const [idx,series] of items.entries())
    flowList.push({samples:array(series),isLow,idx});
  const paths=streamMesh(flowList,m.speed_mps||30,stops.speed);
  scene.add(paths);
  $('density').max=flowList.length;
  const trails=flowTrails(flowList,m.speed_mps||30,ren.getPixelRatio());
  scene.add(trails.points);
  let maxFps=60,lastFrame=-100;
  // Live parts always start from the stock body, including when this frame
  // originally displayed a solved or sealed assembly with parts fused into it.
  const assembly=new T.Group(),partMeshes=new Map();
  scene.add(assembly);assembly.visible=false;
  const road=roadScene(scene,surface,partMeshes,invalidate,cam);
  const paint=new T.MeshLambertMaterial({color:0xc2cdd6,side:T.DoubleSide});
  const accent=new T.MeshLambertMaterial({color:0xff751c,emissive:0x662603,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});
  const outline=new T.LineBasicMaterial({color:0x8d390d,transparent:true,opacity:.86});
  const planes=Array.from({length:6},()=>new T.Plane());
  const other=accent.clone();other.color.setHex(0x179f9c);other.emissive.setHex(0x033d42);
  const pickAssembly=assemblyPicker(ren,cam);
  let press;
  stage.addEventListener('pointerdown',e=>{press=[e.clientX,e.clientY]});
  stage.addEventListener('pointerup',e=>{
    if(!assembly.visible||!press||Math.hypot(e.clientX-press[0],e.clientY-press[1])>4)return;
    const b=stage.getBoundingClientRect();
    const hit=pickAssembly([...partMeshes.values(),body].filter(Boolean),e.clientX-b.left,e.clientY-b.top);
    if(hit&&e.shiftKey&&hit.object===body)window.parent.mountDraftPoint?.(hit.point.toArray());
    else if(hit?.object.userData.partKey)window.parent.selectDraftPart?.(hit.object.userData.partKey)
  });
  let body;
  function renderAssembly(model){
    road.pose(null);road.clearBeam();
    const live=!!model,changed=live!==assembly.visible;
    if(live){
      if(field.state()!=='off')window.parent.dispatchEvent(new Event('xa-hide-field'));
      field.hide()
    }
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
    if(changed&&selected&&!spin)fitSelected();
    update();
  }
  function update(){
    original.visible=!assembly.visible&&!road.active();
    if(road.active()){
      paths.visible=dimensions.visible=false;trails.show(0,0,false);
      $('tip').style.display='none';$('scale').style.visibility='hidden';
      set('caption','车辆响应预览 · 示意参数');invalidate();return
    }
    $('scale').style.visibility='';
    if(assembly.visible){
      paths.visible=dimensions.visible=false;trails.show(0,0,false);
      invalidate();return;
    }
    wire.visible=mode==='mesh';wall.material=wire.visible?dark:cpMat;
    const [upper,low]=counts();
    paths.show(upper,low,$('motion').checked);
    trails.show(upper,low,$('motion').checked);
    dimensions.visible=$('measure').checked;
    indicators(mode,selected);
    set('caption',selected==='base'?'底盘气流　·　车头朝左':sceneCondition());
    invalidate();
  }
  for(let key of ['flow','lowFlow','motion','density','floor','measure'])$(key).oninput=update;
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;update()});
  $('measure').oninput=()=>{if(selected&&!spin)fitSelected();update()};
  const views={home:[-.79,-1.16,.445],front:[-1,0,.045],rear:[1,0,.045],side:[0,-1,.006],top:[0,-.0001,1],base:[0,-.09,-1]};
  function stopSpin(){spin=control.autoRotate=false;$('spin').classList.remove('active')}
  let station=null;
  function view(k,switchPaths=true){
    stopSpin();selected=k;
    if(switchPaths)chooseFlows(k);
    station=null;$('stationGuide').hidden=true;
    control.enableDamping=false;control.update();control.enableDamping=true;
    fitSelected();update()
  }
  function fitGeometry(){
    return assembly.visible?[body,...partMeshes.values()].map(mesh=>mesh.geometry.attributes.position.array):[surface.attributes.position.array]
  }
  let peerGeometry=null;
  function fitSelected(){
    const dir=new V(...views[selected]).normalize();
    const sets=fitGeometry().concat(peerGeometry?.()||[]);
    const frame=fitSurface(sets,1,Math.atan2(dir.y,dir.x),Math.asin(dir.z),stage.clientWidth,stage.clientHeight,Math.tan(cam.fov*Math.PI/360),!assembly.visible&&$('measure').checked);
    if(!frame)return;
    control.target.fromArray(frame.target);
    cam.position.copy(control.target).addScaledVector(dir,frame.distance);
    control.update()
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
  control.addEventListener('start',()=>{stopSpin();station=null;$('stationGuide').hidden=true;selected='';indicators(mode,selected);set('caption',road.active()?'车辆响应预览 · 示意参数':sceneCondition())});
  $('full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('viewport').requestFullscreen()}catch{$('full').title='浏览器不支持全屏'}};
  document.addEventListener('fullscreenchange',()=>{$('full').title=document.fullscreenElement?'退出全屏':'全屏'});
  $('save').onclick=()=>{
    const dst=document.createElement('canvas'),src=ren.domElement;
    dst.width=src.width;dst.height=src.height;
    const c=dst.getContext('2d');c.fillStyle='#faf8f4';c.fillRect(0,0,dst.width,dst.height);c.drawImage(field.blend(src),0,0);
    c.font='bold '+Math.round(18*ren.getPixelRatio())+'px Microsoft YaHei';c.fillStyle='#355174';
    c.fillText((m.vehicle_name||new URLSearchParams(location.search).get('label')||'当前车型')+'   /   '+(road.active()?'车辆响应预览':field.dynamic()?'稳态场输运':assembly.visible?'装配草稿 · 未计算':(mode==='cp'?(pressureSpan?'ΔCp B − A':'Cp'):'Surface Mesh')+'   /   '+sceneCondition()+'   ·   试算'),25,43);
    const a=document.createElement('a');a.download='XunAero-'+(assembly.visible?'draft':mode)+'.png';a.href=dst.toDataURL();a.click()
  };
  let pointer=null;
  stage.onpointermove=e=>{if(assembly.visible||mode!='cp'||e.buttons){pointer=null;pressureProbe(null);return}
    const b=stage.getBoundingClientRect();pointer=[e.clientX-b.x,e.clientY-b.y];invalidate()};
  stage.onpointerleave=()=>{pointer=null;pressureProbe(null)};

  function probe(){
    const [x,y]=pointer;pointer=null;
    pressureProbe(paintCp.read(x,y),x,y,pressureSpan)
  }
  let pending=false,damping=false;
  function invalidate(){if(!pending){requestAnimationFrame(draw);pending=true}}
  function draw(t){
    pending=false;
    // Reproject only during orbit motion. Repeated geometry/flow redraws
    // should leave even the stored camera coordinates unchanged.
    if(spin||damping){damping=false;control.update()}
    floor.visible=$('floor').checked&&cam.position.z>0;
    if((!field.dynamic()&&trails.points.visible)||field.playing()){
      if(!damping&&!spin&&!pointer&&t-lastFrame<1000/maxFps-1){invalidate();return}
      lastFrame=t;trails.frame(t,Number($('playback')?.value)||1);
    }
    if(pointer&&!road.active()&&!assembly.visible&&mode=='cp')probe();
    if(field.dynamic()){paths.visible=false;trails.points.visible=false;paths.userData.muted=true}
    else if(paths.userData.muted){paths.userData.muted=false;update()}
    road.view();field.frame(t,Number($('playback')?.value)||1);ren.render(scene,cam);stats.tick(t);guide();if(spin||trails.points.visible||field.playing())invalidate();
  }
  control.addEventListener('change',()=>{damping=true;invalidate()});
  function resize(){
    if(!stage.clientWidth||!stage.clientHeight)return;
    const previous=cam.aspect;cam.aspect=stage.clientWidth/stage.clientHeight;cam.updateProjectionMatrix();
    if(selected&&!spin)fitSelected();
    else if(previous!==cam.aspect){
      const ratio=Math.max(1,1.5/cam.aspect)/Math.max(1,1.5/previous);
      cam.position.sub(control.target).multiplyScalar(ratio).add(control.target);control.update();
    }
    ren.setSize(stage.clientWidth,stage.clientHeight);invalidate()}
  let pressureSpan=0;
  function difference(values,span){
    paintCp.difference(values,span);pressureSpan=values?span:0;
    $('tip').style.display='none';invalidate()
  }
  function configurePressure(options){
    $('scale').dataset.factor=paintCp.update(options);
    indicators(mode,selected);invalidate();
  }
  window.tunnel={speedKmh:m.speed_mps*3.6,field,beam:road.beam,pose(spec,sample,scale){
    const prior=road.active();
    if(spec&&assembly.visible)throw Error('请先切回已计算方案');
    if(spec&&!prior)field.hide();
    road.pose(spec,sample,scale);if(prior!==road.active())update()
  },isMoving:road.active,stats:stats.read,configurePressure,difference,renderAssembly,airflow:()=>({...trails.info(),maxFps}),budget:fps=>{maxFps=fps===30?30:60},
    framePart:({target,direction,width,height})=>{
      const dist=Math.max(height,width/cam.aspect)*.5/Math.tan(cam.fov*Math.PI/360);
      const eye=new V(...direction).normalize().multiplyScalar(dist).add(new V(...target));
      return {target,position:eye.toArray()};
    },
    size,fitGeometry,unit:1,fitWith:get=>{peerGeometry=get;if(selected&&!spin){fitSelected();invalidate()}},
    preset:()=>spin?'':selected,
    camera:()=>({position:cam.position.toArray(),target:control.target.toArray(),spin}),
    setCamera:({position,target})=>{if(!position)return;selected='';station=null;control.enableDamping=false;cam.position.fromArray(position);control.target.fromArray(target);control.update();control.enableDamping=true;invalidate()},
    capture:()=>{ren.render(scene,cam);return field.blend(ren.domElement).toDataURL()}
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
window.tunnel.geometry=()=>lastModel;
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
