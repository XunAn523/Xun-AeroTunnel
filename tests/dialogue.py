"""Multiturn acceptance on the development database, after all four solves exist."""
from app.agent import *
assert PORT==18764 or (PORT==18766 and PG and os.getenv('AERO_NO_WORKER')=='1')
async def main():
    async with client() as session:
        async def ask(tool,**args):
            reply=await session.call_tool(tool,args)
            assert not reply.isError,reply.content[0].text
            return reply.structuredContent
        c=await ask('conversation_start')
        cid=c['conversation_id']
        async def send(msg):
            out=await ask('conversation_send',conversation_id=cid,text=msg,request_id=uid('example'))
            t=out['turn']
            print(t['engine'],msg,t['reply'][:120],flush=True)
            return out
        a=await send('给原车加尾翼，算一下下压力')
        assert '173.51' in a['turn']['reply']
        b=await send('在这个基础上加后扩散器和一对前风刃，和上一版比较')
        assert '98.06' in b['turn']['reply'] and '25.13' in b['turn']['reply']
        assert b['conversation']['comparison_id']=='cayman-dpnz8f04--cayman-zt4ns2ji'
        c=await send('和原车比较')
        assert '75.45' in c['turn']['reply']
        d=await send('把尾翼去掉，恢复到上一个版本')
        assert d['turn']['error'] and '请回复' in d['turn']['reply']
        e=await send('第二种')
        assert e['conversation']['active_revision_id']==a['conversation']['active_revision_id']
        f=await send('三件分别装在原车上比一下')
        assert all(n in f['turn']['reply'] for n in ('173.51','97.47','23.21'))
        jobs=(await ask('conversation_get',conversation_id=cid))['job_states']
        assert all(j['stage']=='completed' and j['cached'] for j in jobs)
        print('PASS independent runs, complete package, reference switch and clarification')
if __name__=='__main__':asyncio.run(main())