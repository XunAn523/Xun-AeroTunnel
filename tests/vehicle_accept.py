"""Validate two published, independent baselines through MCP. No solve is requested."""
from app.agent import client,BASE
from app import vehicles
from app.spec import ROOT,encode
import asyncio

async def main():
    async with client() as s:
        seen=set()
        async def call(key,**kwargs):
            r=await s.call_tool(key,kwargs)
            if r.isError:raise AssertionError((key,r.content[0].text[:350]))
            seen.add(key)
            return r.structuredContent
        v=(await call('vehicle_list'))['items']
        ids=[vehicles.STOCK,vehicles.GR]
        tags=[next(d['baseline_id'] for d in v if d['vehicle_id']==key) for key in ids]
        assert tags[0]==BASE and tags[1]
        g=await call('vehicle_get',vehicle_id=vehicles.GR)
        same=await call('vehicle_import',artifact_id=g['artifact_id'],spec=g['spec'])
        assert same['vehicle_id']==vehicles.GR
        assert (await call('vehicle_solve',vehicle_id=vehicles.GR))['cached']
        assert all(x['cached'] for x in (await call('vehicle_batch',vehicle_ids=ids))['items'])
        table=await call('vehicle_compare',run_ids=tags)
        cmp=await call('comparison_create',reference=BASE,candidate=tags[1])
        assert all(abs(cmp['delta'][k]-table['rows'][1]['delta'][k])<1e-7 for k in cmp['delta'])
        assert not any(t['available'] for t in cmp['stations'])
        report=await call('report_export',comparison_id=cmp['comparison_id'])
        tag=tags[1]
        assert (await call('baseline_get',vehicle_id=vehicles.GR))['case']==tag
        assert (await call('profile_get',vehicle_id=vehicles.GR))['wheelbase_m']==2.575
        assert (await call('case_verify',run_id=tag))['valid']
        assert len((await call('load_series',run_id=tag))['rows'])==100
        assert (await call('station_get',run_id=tag,x_m=0.))['mean_speed_mps']>0
        assert (await call('streamlines_get',run_id=tag))['count']>0
        probe=await call('surface_probe',run_id=tag,x_m=0.,y_m=0.,z_m=1.31)
        assert probe['distance_m']<.3
        quality=await call('result_quality',run_id=tag)
        assert quality['checkMesh_fv'] and not quality['engineering_release']
        assert {t['run_id'] for t in (await call('case_list',vehicle_id=vehicles.GR))['items']}=={x['run_id'] for x in v[1]['runs']}
        encode(ROOT/'work/multi/verification.json',dict(table=table,report=report,tools=sorted(seen),probe=probe))
        print('Verified',len(seen),'MCP operations',tags,report['url'])
if __name__=='__main__':asyncio.run(main())