"""Exercise all 49 registered operations on a local test instance with the queue disabled."""
from app.agent import *
from app import views
from mcp.types import TextResourceContents
import sys
async def check():
    assert PORT!=18762 and os.environ.get('AERO_NO_WORKER')=='1','Use a dedicated dev server'
    wing=next(r['run_id'] for r in res.runs() if r['parameters']==normalize(WING))
    seen=set()
    async with client() as s:
        live=set(t.name for t in (await s.list_tools()).tools)
        assert live==set(OPS)
        if PG:
            original=json.loads((DATA/'v2/backups/before/tools.json').read_bytes())
            assert {x['name'] for x in original['result']['tools']}<=live
        else:assert len(live)==49
        async def do(k,**kw):
            r=await s.call_tool(k,kw)
            if r.isError:raise ValueError((k,r.content[0].text[:300]))
            seen.add(k)
            return r.structuredContent
        for key in ['project_get','baseline_get','case_list','case_verify','profile_get','template_list','help_get']:
            await do(key)
        assert (await do('template_get',template_id='rear_wing.v1'))['defaults']==normalize(WING)['rear_wing']
        d=await do('design_create',name='验证 · 接口联调')
        did=d['design_id']
        async def edit(kind,**kw):
            nonlocal d
            d=await do(kind,design_id=did,expected_revision=d['revision'],**kw)
        await edit('part_add',template_id='rear_wing.v1',parameters={'span_mm':1400})
        rid=d['revision_id']
        await edit('part_update',part_id='rear_wing',parameters={'geometric_angle_deg':8})
        assert d['parts']['rear_wing']['geometric_angle_deg']==8
        await edit('part_set_enabled',part_id='rear_wing',enabled=False)
        assert not d['active']
        await edit('part_remove',part_id='rear_wing')
        await edit('design_restore',revision_id=rid)
        assert d['active']==normalize(WING)
        await do('design_get',revision_id=rid);await do('design_list',design_id=did)
        a=await do('assembly_check',revision_id=rid)
        preview=await do('assembly_preview',revision_id=rid)
        assert preview['geometry_hash']==a['geometry_hash']
        await do('geometry_export',assembly_id=a['assembly_id'])
        req=dict(assembly_id=a['assembly_id'],revision_id=rid,idempotency_key=uid('test'))
        j=await do('run_submit',**req)
        assert j['run_id']==wing and j['cached']
        assert (await do('run_submit',**req))['job_id']==j['job_id']
        assert (await s.call_tool('run_submit',dict(**req,mode='mesh'))).isError
        for k in ['job_get','job_log']:await do(k,job_id=j['job_id'])
        await do('job_list')
        # No solver should be started: queued/suspended/retried immediately on the dev database.
        q=await do('run_submit',assembly_id=a['assembly_id'],revision_id=rid,mode='mesh')
        assert (await do('job_cancel',job_id=q['job_id']))['stage']=='cancelled'
        q2=await do('job_retry',job_id=q['job_id'])
        assert q2['job_id']!=q['job_id']
        assert (await do('job_cancel',job_id=q2['job_id']))['stage']=='cancelled'
        for k in ['result_get','result_quality','load_series','streamlines_get','artifact_list']:
            await do(k,run_id=wing)
        await do('artifact_get',run_id=wing,name='summary.json')
        await do('surface_probe',run_id=wing,x_m=1.79,y_m=0,z_m=1.2)
        assert round((await do('station_get',x_m=0))['mean_speed_mps'],2)==31.73
        comp=await do('comparison_create',candidate=wing)
        assert 173<comp['delta']['down_N']<174
        for k in ['comparison_get','comparison_explain','report_export']:await do(k,comparison_id=comp['comparison_id'])
        c=await do('conversation_start')
        await do('plan_preview',text='加一个尾翼')
        r=await do('conversation_send',conversation_id=c['conversation_id'],text='加一个尾翼，翼展1400mm、攻角6°，按默认工况比较')
        assert not r['turn'].get('error'),r['turn']
        await do('conversation_get',conversation_id=c['conversation_id'])
        await s.read_resource('aero://runs/'+wing+'/summary')
        await s.read_resource('aero://comparisons/'+comp['comparison_id']+'/table')
        print('OK domain, data and dialogue:',len(seen),flush=True)
        v=await do('view_get')
        vid=v['view_id']
        for k,args in [('view_set_case',{'run_id':wing}),('view_set_mode',{'mode':'mesh'}),('view_set_camera',{'preset':'rear'}),
              ('view_set_layers',{'flow':False,'density':26}),('view_set_station',{'x_m':0}),('view_set_layout',{'split':True,'tab':'loads'}),
              ('view_capture',{})]:
            ack=await do(k,view_id=vid,**args)
            assert ack['status']=='applied',ack
            print(k,ack.get('url','OK'),flush=True)
        if PG:
            key=c['conversation_id'];p={'conversation_id':key}
            await do('conversation_list',query='尾翼')
            msg=await do('conversation_messages',**p)
            folder=await do('folder_create',name=uid('new'))
            fid=folder['id'];await do('folder_list')
            await do('folder_rename',folder_id=fid,expected_version=1,name=uid('edited'))
            await do('conversation_update',**p,folder_id=fid,title='MCP 续聊',expected_version=msg['version'])
            await do('folder_delete',folder_id=fid,expected_version=2)
            assert not (await do('external_preview',**p,text='什么是下压力？'))['enabled']
            async with httpx.AsyncClient(trust_env=False) as api:
                h={'Authorization':'Bearer '+(DATA/'mcp.token').read_text().strip()}
                u=await api.post(HOST+'/api/upload',params={'name':uid('mcp')+'.md'},headers=h,content='# 测站\\n金翼银杉验证资料。'.encode())
                u.raise_for_status()
            x=await do('knowledge_import',artifact_id=u.json()['artifact_id'])
            sid=x['source_id']
            await do('knowledge_list')
            for i in range(65):
                if (await do('knowledge_get',source_id=sid))['versions'][0]['state']=='active':break
                await asyncio.sleep(.3)
            results=await do('knowledge_search',source_ids=[sid],text='金翼银杉')
            await do('citation_get',chunk_id=results['items'][0]['chunk_id'])
            await do('knowledge_reindex',document_version_id=x['document_version_id'])
            await asyncio.sleep(1)
            await do('knowledge_retire',source_id=sid)
            car='gr86-zn8'
            stock=await do('configuration_apply',vehicle_id='cayman-987-2',parts={},preview=True)
            assert stock['cached'] and stock['run_id']==BASE
            items=(await do('vehicle_list'))['items']
            if not any(x['vehicle_id']==car for x in items):
                from app.vehicles import bootstrap
                bootstrap()
            v=await do('vehicle_get',vehicle_id=car)
            assert (await do('vehicle_import',artifact_id=v['artifact_id'],spec=v['spec']))['vehicle_id']==car
            assert (await do('vehicle_solve',vehicle_id='cayman-987-2'))['cached']
            batch=await do('vehicle_batch',vehicle_ids=['cayman-987-2',car])
            gr=batch['items'][1]
            if gr['stage']=='queued':await do('job_cancel',job_id=gr['job_id'])
            await do('vehicle_compare',run_ids=[BASE,gr.get('run_id') or wing])
        assert seen==live,live-seen
        print('PASS',len(seen))
if __name__=='__main__':asyncio.run(check())