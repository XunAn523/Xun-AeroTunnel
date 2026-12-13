"""Read-only job diagnostics, including WSL logs before the mesh is complete."""
from app.store import DATA, WSROOT, END, res, PG, sql
from pathlib import Path
import zipfile,re,time

MESH=('meshing','clone_mesh','mesh_check','quality','snapshot','mesh_export')
labels={'queued':'排队','checking':'检查输入','assembling':'生成装配','meshing':'生成网格',
        'clone_mesh':'复用网格','mesh_check':'网格修复与复检','quality':'网格质量',
        'snapshot':'网格快照','mesh_export':'导出表面','solving':'流场求解',
        'postprocessing':'提取流场','verifying':'核验归档','comparing':'载荷对比',
        'completed':'完成','failed':'失败','interrupted':'中断','cancelled':'取消','mesh_ready':'网格就绪'}
names={'log.blockMesh':'背景网格','log.snappyHexMesh':'加密、贴合与边界层','log.checkMesh':'检查网格',
       'log.extended':'几何检查','log.quality':'质量复检','log.decomposePar':'并行分区',
       'log.potentialFoam':'初始化速度场','log.simpleFoam':'稳态迭代','log.reconstructPar':'合并流场',
       'log.export':'导出壁面','repair':'修复壁面','mesh':'建网记录','solve':'求解记录',
       'speed_clone':'拷贝网格','speed_run':'速度工况','failure':'失败详情',**labels}

def discover(j):
    jid=j['job_id']
    if not re.fullmatch('[a-zA-Z0-9_-]{3,90}',jid):raise ValueError('Invalid job id')
    folder=DATA/('vehicle-runs' if j.get('vehicle_id') else 'jobs')/jid
    choices={f.stem:f for f in folder.glob('*.log') if f.is_file()}
    tag=j.get('case_tag') or j.get('run_id') or ''
    if not re.fullmatch('cayman-[a-z0-9_]{8}',tag):
        mark=folder/'case.txt'
        tag=mark.read_text().strip() if mark.is_file() else ''
        if not tag:
            for name in ('mesh','meshing','clone_mesh','speed_clone','speed_stock','speed_cayman'):
                if name in choices:
                    with choices[name].open('rb') as f:
                        m=re.search(rb'CASE\s+/home/aero/aero-runs/(cayman-[a-z0-9_]{8})',f.read(65536))
                        if m:tag=m[1].decode();break
    files={}
    if re.fullmatch('cayman-[a-z0-9_]{8}',tag):
        base=res.path(tag)/'logs' if j['stage']=='completed' and not j.get('vehicle_id') else WSROOT/tag
        try:files={p.name:p for p in base.glob('log.*') if p.is_file()}
        except OSError:pass
    if not files and j['stage']=='completed' and j.get('run_id'):
        archive=res.path(j['run_id'])/'case.zip'
        if archive.is_file():
            with zipfile.ZipFile(archive) as z:
                files={p.split('/')[1]:(archive,p) for p in z.namelist() if re.fullmatch(r'(?:vehicle|cayman)/log\.[a-zA-Z0-9._-]+',p)}
    for path in (DATA/'jobs'/jid).glob('*.log'):
        if path.is_file():choices.setdefault(path.stem,path)
    choices.update(files)
    return choices

def read(src,cursor=-1,n=12288):
    def block(f,length):
        f.seek(cursor if 0<=cursor<=length else max(length-n,0))
        data=f.read(n)
        # Leave the next partial UTF-8 character for the next request.
        import codecs
        decoder=codecs.getincrementaldecoder('utf8')(errors='replace')
        text=decoder.decode(data,final=f.tell()>=length).replace('\x00','')
        return text,f.tell()-len(decoder.getstate()[0]),length
    if isinstance(src,tuple):
        with zipfile.ZipFile(src[0]) as z,z.open(src[1]) as f:
            return block(f,z.getinfo(src[1]).file_size)
    with src.open('rb') as f:return block(f,src.stat().st_size)

def latest(j,files):
    stage=j['stage']
    if stage=='failed' and 'failure' in files:return 'failure'
    if stage=='mesh_check':
        candidates=[k for k in files if k.startswith(('log.join','log.preQuality','log.tune')) or k in ('repair','mesh_check')]
        if candidates:
            def modified(k):
                try:return files[k].stat().st_mtime_ns
                except (OSError,AttributeError):return 0
            return max(candidates,key=modified)
    if stage in ('mesh_check','postprocessing','verifying','comparing'):
        for name in (stage,'repair' if stage=='mesh_check' else ''):
            if name in files:return name
    if stage in END and 'log.simpleFoam' in files:return 'log.simpleFoam'
    if stage=='solving':
        for name in ('log.export','log.reconstructPar','log.simpleFoam','log.potentialFoam','log.decomposePar','log.quality','log.extended'):
            if name in files:return name
    if not files:return ''
    def stamp(k):
        try:return 0 if isinstance(files[k],tuple) else files[k].stat().st_mtime_ns
        except OSError:return 0
    return max(files,key=stamp)

def logs(j,stage='',cursor=-1):
    files=discover(j);name=stage or latest(j,files)
    timeline=PG and (not name or name=='timeline')
    if name and name not in files and not timeline:raise ValueError('LOG_NOT_FOUND')
    if timeline:
        with sql() as c:
            rows=c.execute("""select created_at,payload->>'stage',payload->>'step'
                from event where kind='job' and target_id=%s order by seq""",(j['job_id'],)).fetchall()
        entries=[];prev=None
        for stamp,phase,n in rows:
            if phase!=prev:
                entries.append(f"{stamp.astimezone():%H:%M:%S}  {labels.get(phase,phase)}  {n or 0}")
                prev=phase
        if j.get('error'):entries.append(j['error'])
        name='timeline';text='\n'.join(entries) or labels.get(j['stage'],j['stage'])
        offset=length=len(text.encode())
    elif name:text,offset,length=read(files[name],cursor)
    else:text,offset,length=j.get('error') or labels.get(j['stage'],j['stage']),0,0
    return dict(text=text,cursor=offset,size=length,stage=name,stages=(['timeline'] if PG else [])+list(files),
                titles=dict({k:names.get(k,k) for k in files},timeline='阶段时间线'),progress=snapshot(j,files))

def snapshot(j,files=None):
    stage=j['stage'];failed=j.get('failed_at') or stage
    seq=['checking']
    if j.get('speed_key'):seq.append('assembling')
    seq+=['clone_mesh' if j.get('mesh_source') or failed=='clone_mesh' else 'meshing','mesh_check']
    if j.get('mode')=='mesh':seq+=['quality','snapshot','mesh_export']
    else:
        seq+=['solving','postprocessing','verifying']
        if j.get('assembly_id'):seq.append('comparing')
    done=stage in ('completed','mesh_ready')
    index=len(seq) if done else seq.index(failed)+1 if failed in seq else 0
    if files is None:files=discover(j) if stage not in END else {}
    name=latest(j,files);hint=names.get(name,name)
    step=j.get('step') or 0
    cells=residual=None
    if name and stage not in END:
        text=read(files[name],n=24576)[0]
        if name in ('log.simpleFoam','solving'):
            steps=re.findall(r'^Time = (\d+)',text,re.M)
            if steps:step=max(step,240*max(0,(j.get('ride_pass') or 1)-1)+int(steps[-1]))
            residuals=re.findall(r'Solving for p, Initial residual = ([^,\n]+)',text)
            if residuals:residual=residuals[-1]
        if stage in MESH:
            found=re.findall(r'\bcells:\s*(\d+)',text)
            if found:cells=int(found[-1])
            it=re.findall(r'(?im)^(?:[a-z ]{1,40}iteration\s*[:=]?\s*\d+)',text)
            if it:hint=it[-1].strip()
            if name.startswith('log.join'):hint='网格修复第 '+name[8:]+' 轮'
            if name in ('repair','mesh_check'):
                steps=re.findall(r'^(?:Repair pass|Wall check).*',text,re.M)
                if steps:hint=steps[-1]
    from app.convergence import live
    return dict(job_id=j['job_id'],stage=stage,label=labels.get(stage,stage),index=index,total=len(seq),stability=live(j,files),
                phases=[dict(stage=k,label=labels[k]) for k in seq],step=step,steps=j.get('total_steps',1000) if j.get('mode')!='mesh' else None,
                hint=hint,log=name,cells=cells,residual_p=residual,
                elapsed_s=max(0,round((j['updated'] if stage in END else time.time())-j['created'])))
