"""MCP cache/preview acceptance. Requires an existing GR86 single-wing result."""
import asyncio
from app import agent,vehicles
from app.spec import BASE,WING,normalize
from app.retrieval import answer

async def run():
    async with agent.client() as client:
        names={t.name for t in (await client.list_tools()).tools}
        assert 'configuration_apply' in names
        seen=set()
        async def call(name,**args):
            r=await client.call_tool(name,args)
            if r.isError:raise AssertionError((name,r.content[0].text[:300]))
            seen.add(name)
            return r.structuredContent
        cars=(await call('vehicle_list'))['items']
        car=next(x for x in cars if x['vehicle_id']==vehicles.GR)
        base=car['baseline_id']
        wing=next(x for x in car['runs'] if x['parameters']==normalize(WING) and x['baseline_id']==base)
        job=next(j for j in (await call('job_list'))['items'] if j.get('run_id')==wing['run_id'] and j.get('compare_to')==base)
        assert job['stage']=='completed'
        preview=await call('configuration_apply',vehicle_id=vehicles.GR,parts=WING,preview=True)
        assert preview['assembly_id']==wing['assembly_id']
        active=await call('configuration_apply',vehicle_id=vehicles.GR,parts=WING)
        assert active['run_id']==wing['run_id'] and active['cached']
        ref=await call('comparison_get',comparison_id=active['comparison_id'])
        assert ref['reference']==base and active['delta']==ref['delta']
        stock=await call('configuration_apply',vehicle_id=vehicles.GR,parts=WING,disabled=['rear_wing'],reference=wing['run_id'])
        assert stock['run_id']==base
        for key,value in ref['delta'].items():assert abs(stock['delta'][key]+value)<1.e-6
        rejected=await client.call_tool('configuration_apply',dict(vehicle_id=vehicles.GR,parts=WING,preview=True,reference=BASE))
        assert rejected.isError
        verdict=await call('case_verify',run_id=active['run_id'])
        assert verdict['valid'] and not verdict['engineering_release']
        # Use an ephemeral chat state. The same MCP clients and retrieval functions serve real messages.
        chat=dict(active_revision_id=preview['revision_id'],run_id=base,baseline=base,vehicle_id=vehicles.GR,history=[],jobs=[])
        plan=agent.parse('开始计算',normalize(WING),{})
        assert plan['action']=='resume'
        reply=await agent.execute(chat,plan,call,'accept-'+wing['run_id'],'')
        assert '复用' in reply and chat['comparison_id']==ref['comparison_id']
        m={'text':'单尾翼相对原车的下压力和风阻是多少？'}
        assert answer(chat,m) and m['fact_ids']==[base,wing['run_id']]
        assert f"{ref['delta']['drag_N']:+.2f} N" in m['reply']
        await agent.execute(chat,agent.parse('回到原车',normalize(WING),{}),call,'back','')
        assert chat['run_id']==base and not chat['active_revision_id']
        rerun=await call('job_get',job_id=job['job_id'])
        assert rerun['stage']=='completed'
        print('PASS',len(names),'MCP operations, verified',len(seen),'and reverse reference, agent reuse, citations and base switch')
        print(active['conclusion'])
if __name__=='__main__':asyncio.run(run())
