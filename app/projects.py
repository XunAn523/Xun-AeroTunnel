"""Read-only multi-vehicle studies with immutable versions and explicit report publishing."""
from app.store import get,put,all_of,sql,pack,once,uid,now,digest
from app.fleet import matrix,directory
from app.diagnostics import assess,RULE
import csv,io,json,html

def changes(a,b):
    before,after=a['parameters'],b['parameters'];items=[]
    for k in sorted(before.keys()|after.keys()):
        if k not in before:items.append('新增 '+k)
        elif k not in after:items.append('移除 '+k)
        else:
            for n in sorted(before[k].keys()|after[k].keys()):
                old,new=before[k].get(n),after[k].get(n)
                if old!=new:items.append(f'{k}.{n} {old} → {new}')
    return items

def review(selection):
    allowed={'vehicle_ids','schemes','references','speeds_kmh','pins','mode','example','view'}
    if set(selection)-allowed:raise ValueError('未知项目筛选字段')
    args={k:v for k,v in selection.items() if k not in ('mode','view','example')}
    mode=selection.get('mode','stock')
    if mode not in ('stock','previous','fixed'):raise ValueError('未知参照方式')
    if mode!='fixed':args.pop('references',None)
    if selection.get('example'):
        raw=matrix(vehicle_ids=args.get('vehicle_ids'))
        order=[set(),{'rear_wing'},{'rear_wing','front_canard'}]
        chosen={}
        for car in raw['vehicles']:
            keys=[]
            for group in order:
                matches=[s['scheme_id'] for s in car['schemes'] if set(s['parameters'])==group]
                if len(matches)>1:raise ValueError(car['name']+' 有同名版本，请在方案对比明确勾选')
                keys.extend(matches)
            chosen[car['vehicle_id']]=keys
        args.update(schemes=chosen,vehicle_ids=list(chosen))
    if not args.get('vehicle_ids') and args.get('schemes'):args['vehicle_ids']=list(args['schemes'])
    table=matrix(**args)
    if not table['series']:raise ValueError('未选择方案')
    refs={car['vehicle_id']:car['reference'] for car in table['vehicles']}
    orders={v:[] for v in refs}
    for s in table['series']:orders[s['vehicle_id']].append(s['scheme_id'])
    required={v:list(dict.fromkeys([*lst,refs[v]])) for v,lst in orders.items()}
    source=matrix(**dict(args,schemes=required))
    points={(s['vehicle_id'],s['scheme_id'],p['speed_kmh']):p['run'] for s in source['series'] for p in s['points']}
    catalog={x['run_id']:x for x in points.values() if x}
    names={car['vehicle_id']:car['name'] for car in table['vehicles']}
    rows=[]
    for s in table['series']:
        v=s['vehicle_id'];k=s['scheme_id'];seq=orders[v];i=seq.index(k)
        target=seq[i-1] if mode=='previous' and i else (seq[0] if mode=='previous' else refs[v])
        for p in s['points']:
            speed=p['speed_kmh'];a=points[v,target,speed];b=p['run']
            state='缺少算例' if not b else '缺少同速参照' if not a else '参照' if k==target else '可比较'
            diag=assess(a,b) if state=='可比较' else None
            if diag and diag['reason']:state=diag['reason']
            rows.append(dict(vehicle_id=v,vehicle=names[v],scheme_id=k,scheme=s['name'],speed_kmh=speed,
                reference_scheme=target,reference=a and a['run_id'],candidate=b and b['run_id'],state=state,
                changes=changes(a,b) if diag else [],diagnostic=diag))
    frozen=dict(vehicle_ids=list(orders),schemes=orders,references=refs,speeds_kmh=table['speeds_kmh'],
                mode=mode,view=selection.get('view',{}),pins=sorted(catalog))
    if len(pack(frozen['view']))>8000:raise ValueError('视图参数过长')
    return dict(selection=frozen,rows=rows,runs=catalog,rule=RULE,available=table['available'],missing=table['missing'],
        comparable=sum(r['state']=='可比较' for r in rows),submitted=False,engineering_release=False)

def save(name,selection,notes,project_id,expected,key):
    name=name.strip()
    if not name or len(name)>72 or len(notes)>5000:raise ValueError('名称需为 1–72 字，备注最多 5000 字')
    snapshot=review(selection)
    def commit(c):
        pid=project_id or uid('engineering')
        head=get('engineering_head',pid,c,True)
        if project_id and not head:raise ValueError('项目不存在')
        if (head or {}).get('version',0)!=expected:raise ValueError('STALE_PROJECT 版本已更新，请重新打开')
        rev=expected+1
        summary=dict(project_id=pid,name=name,version=rev,updated=now(),available=snapshot['available'],
                     missing=snapshot['missing'],comparable=snapshot['comparable'],archived=False)
        put('engineering_revision',pid+'-'+str(rev),dict(**snapshot,**summary,notes=notes),c)
        return put('engineering_head',pid,summary,c)
    return once(key,['engineering_save',name,selection,notes,project_id,expected],commit)

def load(project_id,version=0):
    head=get('engineering_head',project_id)
    data=get('engineering_revision',project_id+'-'+str(version or head['version']))
    data['latest']=head['version']
    known=data['runs']
    current={r['run_id']:r for r in directory(vehicle_ids=data['selection']['vehicle_ids'])}
    changed=[k for k,r in known.items() if k not in current or r['manifest']!=current[k]['manifest'] or r.get('source_sha256')!=current[k].get('source_sha256')]
    data['unavailable']=changed
    s=data['selection']
    data['new_runs']=[k for k,r in current.items() if k not in known and r['speed_kmh'] in s['speeds_kmh'] and
        r['scheme_id'] in [*s['schemes'][r['vehicle_id']],s['references'][r['vehicle_id']]]]
    return data

def archive(project_id,expected,archived,key):
    def commit(c):
        h=get('engineering_head',project_id,c)
        if h['version']!=expected:raise ValueError('STALE_PROJECT 版本已更新')
        return put('engineering_head',project_id,dict(h,archived=archived,updated=now()),c)
    return once(key,['engineering_archive',project_id,expected,archived],commit)

def export(data,fmt):
    if fmt=='json':return pack(data).encode()
    fields=('front_down_N','rear_down_N','down_N','drag_N','Cd','CdA','power_W')
    labels=['前轴 N','后轴 N','总下压力 N','风阻 N','Cd','CdA m²','阻力功率 W']
    rows=[['车型','方案','km/h','状态','A','B',*labels,*['Δ '+k for k in labels],'质量','参数变化','诊断']]
    for r in data['rows']:
        case=data['runs'].get(r['candidate'],{});d=r['diagnostic'] or {};val=case.get('values',{})
        rows.append([r['vehicle'],r['scheme'],r['speed_kmh'],r['state'],r['reference'],r['candidate'],
             *[val.get(k) for k in fields],*[(d.get('delta') or {}).get(k) for k in fields],case.get('quality'),
             '、'.join(r['changes']),d.get('conclusion')])
    if fmt=='csv':
        out=io.StringIO()
        for row in rows:
            csv.writer(out).writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x for x in row])
        return out.getvalue().encode('utf-8-sig')
    def esc(v):return html.escape(str(v if v is not None else '—'))
    lines=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>工程复盘</title><style>body{max-width:1200px;margin:4% auto;color:#18344a;font:14px/1.6 system-ui}section{border-top:2px solid #254154;break-inside:avoid;margin:18px 0;padding:8px}table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #ced8de;padding:4px;text-align:right}td:first-child{text-align:left}strong{color:#a34617}pre{white-space:pre-wrap;overflow-wrap:anywhere}p{white-space:pre-wrap}</style>']
    lines+=['<h1>'+esc(data['name'])+' · v'+str(data['version'])+'</h1>','<strong>仅供趋势筛选 · 保留原始质量警告 · 下压力向下为正</strong>',
            '<p>已记录 %s 格，缺失 %s 格。末 100 步均值，Δ 为同车 B − A。分段仅检查迭代方向，不能作为独立试验。参数变化表示组合差异，不能推算单件独立受力。</p>'%(data['available'],data['missing']),
            '<p>'+esc(data['notes'])+'</p>']
    if data['unavailable']:lines.append('<strong>来源变化或不可用，仅供历史查阅 '+esc(data['unavailable'])+'</strong>')
    for row,r in zip(rows[1:],data['rows']):
        lines.append('<section><b>'+esc(' · '.join(map(str,row[:4])))+' km/h</b><p>A '+esc(row[4])+'　B '+esc(row[5])+'　'+esc(row[-3])+'</p>')
        if r['candidate']:
            lines.append('<table>')
            av=data['runs'].get(r['reference'],{}).get('values',{})
            for vec in [['指标',*labels],['A',*[av.get(k) for k in fields]],['B',*row[6:13]],['Δ',*row[13:20]]]:
                lines.append('<tr>'+''.join('<td>'+esc(round(x,5) if isinstance(x,float) else x)+'</td>' for x in vec)+'</tr>')
            lines.append('</table><p>'+esc(row[-2])+'</p><p>'+esc(row[-1])+'</p>')
        lines.append('</section>')
    lines.append('<h2>来源与计算规则</h2><pre>'+esc(json.dumps(dict(rule=data['rule'],selection=data['selection'],runs=data['runs']),ensure_ascii=False,indent=2))+'</pre></html>')
    return ''.join(lines).encode()

def publish(project_id,version,fmt):
    from app import objects
    data=load(project_id,version)
    name=project_id+'-v'+str(data['version'])+'.'+fmt
    aid=objects.register(export(data,fmt),'engineering_report',name)
    return dict(url='/engineering-file/'+aid,name=name,artifact_id=aid,version=data['version'],project_id=project_id)
