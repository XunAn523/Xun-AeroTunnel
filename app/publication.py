"""Validate evidence before publishing structured results."""
from app.spec import *
from app import objects as obj,results as res
from app.database import sql,J
import csv,collections
def attach(c,table,key,folder):
    assert table in ('run','comparison','assembly','job')
    prefix=folder.relative_to(ROOT).as_posix()+'/'
    c.execute(f"""insert into {table}_file select %s,substr(path,%s),artifact_id from file_index where starts_with(path,%s)
                on conflict ({table}_id,role) do update set artifact_id=excluded.artifact_id""",(key,len(prefix)+1,prefix))
def checkpoint(tag):
    import subprocess
    subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','python3','-m','tools.archive_checkpoint',tag],
                   check=True,creationflags=0x8000000)
    folder=DATA/'mesh'/tag
    upload(folder)
    with sql(True) as c:
        if c.execute('select 1 from run where id=%s',(tag,)).fetchone():attach(c,'run',tag,folder)
def upload(folder):
    for f in folder.rglob('*'):
        if f.is_file():obj.register(f,'published')
def assembly(c,aid,params,geo,checks):
    c.execute("""insert into assembly values(%s,%s,%s,%s,%s,%s) on conflict(id) do update set
     checks=excluded.checks,geo_sha=excluded.geo_sha""",(aid,J(params),checks.get('source_body',BODY),checks.get('version',VERSION),geo,J(checks)))
    attach(c,'assembly',aid,ASSEMBLIES/aid)
def stub(c,tag,aid=None,status='mesh_only',data=None):
    c.execute("""insert into run(id,baseline_id,assembly_id,profile_id,profile_hash,status,solver,speed_mps,yaw_deg,ref_area_m2,diagnostics)
    values(%s,%s,%s,%s,'unknown',%s,'v2412',30,0,1.992355,%s) on conflict do nothing""",
    (tag,BASE,aid,PROFILE if status!='legacy' else 'legacy',status,J(data or {})))
    attach(c,'run',tag,(DATA/'mesh'/tag if status=='mesh_only' else RESULTS/tag))
def publish_stations(c,tag,m,p):
    st=m['underbody'];cnt=collections.Counter();samples=[]
    with (p/'underbody.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            x=round(float(r['x_m'])*1000);cnt[x]+=1
            samples.append((tag,x,cnt[x],int(r['cell_id']),*[float(r[k]) for k in ['y_m','z_m','Ux_m_s','Uy_m_s','Uz_m_s','p_Pa']],J(r)))
    for t in st['stations']:
        x=round(t['x_m']*1000);ok=t.get('available',True)
        if cnt[x]!=(st['points_per_station'] if ok else 0):raise ValueError('SAMPLE_COUNT')
        c.execute("insert into station values(%s,%s,%s,%s,%s,%s,%s,%s)",(tag,x,ok,round(st['width_m']*1000),round(st['height_m']*1000),cnt[x],t.get('mean_speed_mps'),t.get('partial_Q_m3s')))
    with c.cursor().copy('copy station_sample from stdin') as cp:
        for s in samples:cp.write_row(s)

def publish(tag,existing=False):
    fleet=res.imported(tag)
    proof=res.verify(tag,True,fleet);p=res.path(tag);m=res.summary(tag,fleet)
    if not fleet and proof['profile']!=res.verify(BASE)['profile']:raise ValueError('INCOMPARABLE_RUNS')
    rows=list(res.rows(tag))
    if len(rows)!=1000 or any(i!=r['Time'] for i,r in enumerate(rows,1)):raise ValueError('RUN_INCOMPLETE')
    if not existing:
        upload(p)
        if not fleet and tag!=BASE:obj.register(DATA/'verified'/(tag+'.json'),'verified')
    data=(p/'scene.json').read_text(encoding='utf8') if fleet else (p/'Cayman.html').read_text(encoding='utf8').split('type="application/json">',1)[1].split('</script>',1)[0]
    json.loads(data)
    scene=obj.register(data.encode(),'scene','scene.json','scene/'+tag)
    v=m.get('variant',{});aid=v.get('assembly_id')
    prefix=p.relative_to(ROOT).as_posix()+'/'
    with sql() as c:
        evidence=dict(c.execute("select substr(path,%s),sha from file_index join artifact on artifact_id=id where starts_with(path,%s)",(len(prefix)+1,prefix)))
    for k,h in decode(p/'checksums.json').items():
        if evidence.get(k)!=h:raise ValueError('缺少原件 '+k)
        obj.s3.head_object(**obj.address(h))
    with sql(True) as c:
        if aid and not fleet:assembly(c,aid,v['parameters'],decode(p/'logs/geometry.json')['stl_sha256']['body'],m['part_checks'])
        if fleet:
            c.execute("""insert into run(id,baseline_id,vehicle_id,profile_id,profile_hash,status,solver,speed_mps,yaw_deg,ref_area_m2)
               values(%s,%s,%s,'road-108-v1',%s,'importing','v2412',30,0,%s)""",
               (tag,v.get('baseline',tag),m['vehicle_id'],proof['profile'],m['area_m2']))
            attach(c,'run',tag,p)
        else:stub(c,tag,aid,'importing')
        c.execute("""update run set assembly_id=%s,profile_hash=%s,status='verified',quality='QUALITY_WARNING',verified_at=now(),
             first_step=901,last_step=1000,manifest_sha=%s,diagnostics=%s where id=%s""",
             (aid,proof['profile'],sha(p/'checksums.json'),J(m),tag))
        c.execute("insert into run_file values(%s,'scene.json',%s) on conflict(run_id,role) do update set artifact_id=excluded.artifact_id",(tag,scene))
        for table in ['station_sample','station','load_step']:c.execute('delete from '+table+' where run_id=%s',(tag,))
        with c.cursor().copy('copy load_step from stdin') as cp:
            for i,r in enumerate(rows,1):cp.write_row((tag,i,*[r[k] for k in ['lift_N','front_down_N','rear_down_N','drag_N','pitch_Nm','Cd','Cl','res_p']],J(r)))
        publish_stations(c,tag,m,p)
        if not c.execute('select 1 from vehicle_load where id=%s',(tag,)).fetchone():raise ValueError('INELIGIBLE')
def comparison(d,existing=False):
    key=d['comparison_id'];folder=DATA/'comparisons'/key
    if not existing:upload(folder)
    with sql(True) as c:
        c.execute("""insert into comparison(id,reference_id,candidate_id,calc_version,values_json,proof)
            values(%s,%s,%s,%s,%s,%s) on conflict(id) do update set values_json=excluded.values_json,proof=excluded.proof""",
            (key,d['reference'],d['candidate'],VERSION,J(d),J(d['proof'])))
        attach(c,'comparison',key,folder)
def require_evidence(tags,*,include_base=True):
    for tag in (set(tags)|({BASE} if include_base else set())):
        metrics(tag)
        with sql() as c:
            files=dict(c.execute("""select role,sha from run_file f join artifact a on a.id=f.artifact_id
                join blob b using(sha) where run_id=%s and b.state='ready'""",(tag,)))
        if any(k not in files for k in ['case.zip','geometry.zip','summary.json','iterations.csv','underbody.csv','scene.json','checksums.json']):raise ValueError('缺少已发布的原件')
        try:
            for role in ['case.zip','geometry.zip','summary.json','iterations.csv','underbody.csv','scene.json','checksums.json']:
                obj.s3.head_object(**obj.address(files[role]))
        except Exception as e:raise ValueError('原件暂不可用，已暂停新对比与缓存复用') from e
def catalog():
    with sql() as c:
        return [dict(run_id=tag,name=res.label(d),assembly_id=aid,parameters=d.get('variant',{}).get('parameters',{}),steps=1000)
            for tag,d,aid in c.execute("select id,diagnostics,assembly_id from run where id in (select id from eligible_load) order by id<>%s,verified_at",(BASE,))]
def metrics(tag):
    if tag.startswith('flow-'):
        with sql() as c:
            if c.execute("select 1 from run where id=%s and profile_id='road-speed-v1' and id in (select id from case_catalog)",(tag,)).fetchone():
                from app.speed import point_values
                v=point_values(c,tag)['values']
                return dict(v,lift_N=-v['down_N'])
    with sql() as c:
        view='vehicle_load' if res.imported(tag) else 'eligible_load'
        row=c.execute(f'select down_n,front_n,rear_n,drag_n,cd,cl,pitch_nm from {view} where id=%s',(tag,)).fetchone()
        if not row:raise ValueError('未核验或载荷不完整')
        return dict(zip(res.FIELDS,row))
def import_runs():
    tags={x['run_id'] for x in res.runs()}
    for tag in [BASE]+sorted(tags-{BASE}):
        publish(tag,True)
        print(tag,metrics(tag)['down_N'],flush=True)
    with sql(True) as c:
        for p in RESULTS.glob('cayman-*'):
            if p.name not in tags:stub(c,p.name,status='legacy')
    for f in (DATA/'comparisons').glob('*/compare.json'):
        d=decode(f)
        if {d['reference'],d['candidate']}<=tags:comparison(d,True)
if __name__=='__main__':import_runs()