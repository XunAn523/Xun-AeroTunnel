import sys,asyncio,os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app import store
async def main():
    p=StdioServerParameters(command=sys.executable,args=['-m','app.stdio'],env={'AERO_PORT':str(store.PORT),'PYTHONPATH':'','AERO_V2':os.getenv('AERO_V2','live' if store.PG else 'off')},cwd=str(store.ROOT))
    async with stdio_client(p) as (r,w):
        async with ClientSession(r,w) as session:
            await session.initialize()
            t=await session.list_tools()
            assert len(t.tools)==(71 if store.PG else 49)
            sample=await session.call_tool('station_get',{'x_m':0.})
            assert not sample.isError,sample
            assert round(sample.structuredContent['mean_speed_mps'],2)==31.73
            r=await session.read_resource('aero://runs/'+store.BASE+'/summary')
            assert r.contents and 'underbody' in r.contents[0].text
            print(len(t.tools),'PASS tools, baseline station and summary via stdio')
if __name__=='__main__':asyncio.run(main())
