"""Read-only multi-vehicle studies with immutable versions and explicit report publishing."""
from app.store import get,put,all_of,sql,pack,once,uid,now,digest
from app.fleet import matrix,directory
from app.diagnostics import assess,RULE
import csv,io,json,html,base64
from app import objects

def check_images(selection,rows):
    view=selection.get('view') or {}
    if not isinstance(view,dict):raise ValueError('无效的视图参数')
    valid={r['reference']+'|'+r['candidate'] for r in rows if r['reference'] and r['candidate']}
    pairs=view.get('pairs',{})
    if not isinstance(pairs,dict) or len(pairs)>24:raise ValueError('每版最多记录 24 组视图')
    for k,s in pairs.items():
        if k not in valid or not isinstance(s,dict):raise ValueError('视图不属于当前比较，请重新选择')
        refs=s.get('images',[])
        if not isinstance(refs,list) or len(refs)!=2:raise ValueError('缺少 A/B 视图')
        for aid in refs:
            if not isinstance(aid,str) or objects.info(aid)[2]!='engineering_capture':raise ValueError('无效的工程截图')

def evidence_issues(known):
    from app.publication import require_evidence
    if known and not objects.ready():return list(known)
    missing=[]
    for tag in known:
        try:require_evidence([tag],include_base=False)
        except ValueError:missing.append(tag)
    return missing

def capture(image):
    if not isinstance(image,str) or len(image)>6000000 or not image.startswith('data:image/png;base64,'):
        raise ValueError('需要不超过 4 MiB 的 PNG')
    b=base64.b64decode(image.split(',',1)[1],validate=True)
    if len(b)>4194304 or not b.startswith(b'\x89PNG\r\n\x1a\n') or b[-8:-4]!=b'IEND':
        raise ValueError('截图格式或长度无效')
    return dict(artifact_id=objects.register(b,'engineering_capture','review.png'))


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
    if not isinstance(selection.get('view',{}),dict):raise ValueError('无效视图设置')
    if 'example' in selection and type(selection['example'])!=bool:raise ValueError('无效示例开关')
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
    if len(pack(frozen['view']))>32000:raise ValueError('视图参数过长')
    from app.vehicles import vehicle_list
    profiles={v['vehicle_id']:v.get('profile') for v in vehicle_list()['items'] if v['vehicle_id'] in orders}
    return dict(profiles=profiles,selection=frozen,rows=rows,runs=catalog,rule=RULE,available=table['available'],missing=table['missing'],
        comparable=sum(r['state']=='可比较' for r in rows),submitted=False,engineering_release=False)

def save(name,selection,notes,project_id,expected,key):
    name=name.strip()
    if not name or len(name)>72 or len(notes)>5000:raise ValueError('名称需为 1–72 字，备注最多 5000 字')
    def commit(c):
        snapshot=review(selection)
        if 'pins' in selection and set(selection['pins'])!=set(snapshot['runs']):
            raise ValueError('STALE_PROJECT 算例清单已变化，请刷新复盘后再保存')
        check_images(snapshot['selection'],snapshot['rows'])
        if evidence_issues(snapshot['runs']):raise ValueError('原件暂不可用，不能固定为新版本')
        pid=project_id or uid('engineering')
        head=get('engineering_head',pid,c,True)
        if project_id and not head:raise ValueError('项目不存在')
        if head and head['archived']:raise ValueError('请先恢复已归档项目')
        if (head or {}).get('version',0)!=expected:raise ValueError('STALE_PROJECT 版本已更新，请重新打开')
        rev=expected+1
        summary=dict(project_id=pid,name=name,version=rev,updated=now(),available=snapshot['available'],
                     missing=snapshot['missing'],comparable=snapshot['comparable'],archived=False)
        put('engineering_revision',pid+'-'+str(rev),dict(snapshot,**summary,notes=notes),c)
        return put('engineering_head',pid,summary,c)
    return once(key,['engineering_save',name,selection,notes,project_id,expected],commit)

def load(project_id,version=0):
    head=get('engineering_head',project_id)
    data=get('engineering_revision',project_id+'-'+str(version or head['version']))
    data['latest']=head['version'];data['archived']=head['archived']
    known=data['runs']
    current={r['run_id']:r for r in directory(vehicle_ids=data['selection']['vehicle_ids'])}
    changed=[k for k,r in known.items() if k not in current or r['manifest']!=current[k]['manifest'] or r.get('source_sha256')!=current[k].get('source_sha256')]
    data['unavailable']=list(dict.fromkeys(changed+evidence_issues(known)))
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
    if fmt not in ('html','json','csv'):raise ValueError('无效报告格式')
    if fmt=='json':return pack(data).encode()
    fields=('front_down_N','rear_down_N','down_N','drag_N','Cd','CdA','power_W')
    labels=['前轴 N','后轴 N','总下压力 N','风阻 N','Cd','CdA m²','阻力功率 W']
    rows=[['车型','方案','km/h','状态','A','B',*labels,*['Δ '+k for k in labels],'质量','参数变化','诊断']]
    rows[0]+= ['方案编号','清单摘要','规则版本','原件状态']+[k+' '+n for k in labels[:4] for n in ['Δ 901–950','Δ 951–1000','分段方向']]
    for r in data['rows']:
        case=data['runs'].get(r['candidate'],{});d=r['diagnostic'] or {};val=case.get('values',{})
        rows.append([r['vehicle'],r['scheme'],r['speed_kmh'],r['state'],r['reference'],r['candidate'],
             *[val.get(k) for k in fields],*[(d.get('delta') or {}).get(k) for k in fields],case.get('quality'),
             '、'.join(r['changes']),d.get('conclusion'),r['scheme_id'],case.get('manifest'),data['rule'],
             '原件不可用' if any(k in data.get('unavailable',[]) for k in [r['candidate'],r['reference']]) else ''])
        for k in fields[:4]:
            m=d.get('metrics',{}).get(k,{})
            rows[-1].extend([*(m.get('halves') or [None,None]),m.get('judgement')])
    if fmt=='csv':
        out=io.StringIO()
        for row in rows:
            csv.writer(out).writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x for x in row])
        return out.getvalue().encode('utf-8-sig')
    def esc(v):return html.escape(str(v if v is not None else '—'))
    lines=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>工程复盘</title><style>body{max-width:1200px;margin:4% auto;color:#18344a;font:14px/1.6 system-ui}section{border-top:2px solid #254154;break-inside:avoid;margin:18px 0;padding:8px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}h1,h2{line-height:1.25}summary{cursor:pointer}thead{background:#eef3f6}thead td{white-space:nowrap}@media print{body{font-size:11px;margin:0}section{break-inside:avoid}}td{border-bottom:1px solid #ced8de;padding:4px;text-align:right}td:first-child{text-align:left}strong{color:#a34617}pre{white-space:pre-wrap;overflow-wrap:anywhere}p{white-space:pre-wrap}</style>']
    lines+=['<h1>'+esc(data['name'])+' · v'+str(data['version'])+'</h1>','<strong>仅供趋势筛选 · 保留原始质量警告 · 下压力向下为正</strong>',
            '<p>已记录 %s 格，缺失 %s 格。末 100 步均值，Δ 为同车 B − A。分段仅检查迭代方向，不能作为独立试验。参数变化表示组合差异，不能推算单件独立受力。</p>'%(data['available'],data['missing']),
            '<p>'+esc(data['notes'])+'</p>']
    if data['unavailable']:lines.append('<strong>来源变化或不可用，仅供历史查阅 '+esc(data['unavailable'])+'</strong>')
    lines.append('<h2>同车同速增量</h2><table><thead><tr><td>车型与对照</td><td>km/h</td><td>前轴 N</td><td>后轴 N</td><td>总下压力 N</td><td>风阻 N</td><td>分段提示</td></tr></thead>')
    for r in data['rows']:
        d=r['diagnostic']
        if not d or not d['delta']:continue
        a=data['runs'][r['reference']]
        alerts=[m['label']+' '+m['judgement'] for m in d['metrics'].values() if m['judgement']!='两段同向']
        brief=[r['vehicle']+' · '+a['scheme']+' → '+r['scheme'],r['speed_kmh'],*[f"{d['delta'][k]:+.2f}" for k in fields[:4]],'、'.join(alerts) or '见稳定性检查']
        lines.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in brief)+'</tr>')
    lines.append('</table><h2>逐项载荷与证据</h2>')
    pairs=data['selection'].get('view',{}).get('pairs',{})
    for row,r in sorted(zip(rows[1:],data['rows']),key=lambda x:(not x[1]['diagnostic'],not x[1]['candidate'])):
        lines.append('<section><b>'+esc(' · '.join([row[0],row[1],str(row[2])+' km/h',row[3]]))+'</b><p>A '+esc(row[4])+'　B '+esc(row[5])+'　'+esc(row[20])+'</p>')
        if r['candidate']:
            lines.append('<table>')
            av=data['runs'].get(r['reference'],{}).get('values',{})
            for vec in [['指标',*labels],['A',*[av.get(k) for k in fields]],['B',*row[6:13]],['Δ',*row[13:20]]]:
                lines.append('<tr>'+''.join('<td>'+esc(round(x,5) if isinstance(x,float) else x)+'</td>' for x in vec)+'</tr>')
            lines.append('</table><p>'+esc(row[21])+'</p><p>'+esc(row[22])+'</p>')
            if (r['diagnostic'] or {}).get('metrics'):
                lines.append('<table><tr><td>载荷 / N</td><td>Δ 901–950</td><td>Δ 951–1000</td><td>方向</td><td>稳定性 A / B</td></tr>')
                for m in r['diagnostic']['metrics'].values():
                    x=[m['label'],*([f'{n:+.3f}' for n in m['halves']] or ['—','—']),m['judgement'],' / '.join('通过' if b else '警告' for b in m['loads_pass'])]
                    lines.append('<tr>'+''.join('<td>'+esc(y)+'</td>' for y in x)+'</tr>')
                lines.append('</table>')
                if any('trend' in m for m in r['diagnostic']['metrics'].values()):
                    lines.append('<p>末 50 / 100 / 200 步差值（N）</p>')
                    for m in r['diagnostic']['metrics'].values():
                        w=m.get('trend',{})
                        lines.append('<p>'+esc(m['label']+'　'+' / '.join(f'{v:+.3f}' for v in w.get('deltas',[]))+'　'+w.get('verdict',''))+'</p>')
            pair=pairs.get(str(r['reference'])+'|'+str(r['candidate']))
            if pair:
                lines.append('<p>用户固定视图 · 左 A / 右 B　'+esc(pair.get('label'))+'</p>')
                for aid in pair['images']:
                    try:
                        if objects.info(aid)[2]!='engineering_capture':raise ValueError()
                        img=base64.b64encode(objects.read(aid)).decode()
                        lines.append('<img width="49%" alt="复盘视图" src="data:image/png;base64,'+img+'">')
                    except Exception:lines.append('<strong>截图不可用</strong>')
        lines.append('</section>')
    lines.append('<details><summary>来源与计算规则</summary><pre>'+esc(json.dumps(dict(rule=data['rule'],profiles=data.get('profiles',{}),selection=data['selection'],runs=data['runs']),ensure_ascii=False,indent=2))+'</pre></details></html>')
    return ''.join(lines).encode()

def publish(project_id,version,fmt):
    from app import objects
    data=load(project_id,version)
    name=project_id+'-v'+str(data['version'])+'.'+fmt
    aid=objects.register(export(data,fmt),'engineering_report',name)
    return dict(url='/engineering-file/'+aid,name=name,artifact_id=aid,version=data['version'],project_id=project_id)

def answer(text):
    """Exact read-only replay for local chat, including when an LLM is unavailable."""
    import re
    if re.search('偏航|侧风|实测|实车|启动|提交|改成|改为|训练|采样|归档项目|恢复项目',text):return
    explicit=re.search(r'\b(engineering-[0-9a-f]{14})\b(?:\s*[vV](\d+))?',text)
    if explicit:
        data=load(explicit[1],int(explicit[2] or 0))
        title=data['name']+' · v'+str(data['version'])+' · '+data['project_id']
    elif re.search('所有车|多车|两车|各车|两台车|两款车',text) and re.search('风刃|风刀',text) and re.search('逐级|复盘|对比|比较|变化|前后轴',text):
        if re.search(r'扩散|自定义|指定|攻角|翼展|mm|°|改装件库|端板|m/s',text,re.I):return
        speeds=re.findall(r'(\d+(?:\.\d+)?)\s*(?:km/?h|kph|公里每小时)',text,re.I)
        if re.search(r'[\d.]\s*[,，、和至到]\s*\d',text):return
        args=dict(example=True,mode='stock' if re.search('对原车|相对原车|对比原车',text) else 'previous')
        if speeds:args['speeds_kmh']=list(map(float,speeds))
        data=review(args)
        title='原车、尾翼、尾翼加前风刃 · '+('各自对原车' if args['mode']=='stock' else '逐级对比')
    else:return
    lines=[title,f"已有 {data['available']} 格，缺少 {data['missing']} 格。同车同速，差值为整套装配的变化。"]
    refs={}
    for row in data['rows']:
        d=row['diagnostic']
        if not d:continue
        a,b=(data['runs'][row[k]] for k in ('reference','candidate'))
        for x in (a,b):refs[x['run_id']]=dict(run_id=x['run_id'],title=x['name']+' · '+x['run_id'],field='down_N')
        lines.append(f"{row['vehicle']} · {row['speed_kmh']:g} km/h · {a['scheme']} → {b['scheme']}　"+d['conclusion'])
    if data.get('unavailable'):lines.append('部分原件不可用，仅列出固定版本的历史数据。')
    if '保存' in text:lines.append('尚未写入项目。可在「方案对比 → 项目复盘」核对清单并保存。')
    return '\n'.join(lines),list(refs.values())
