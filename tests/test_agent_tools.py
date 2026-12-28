"""No real model calls or queue writes. Fake MCP replies test the tool policy and confirmation flow."""
import os,json,unittest
from unittest.mock import patch
from types import SimpleNamespace
from app import chat_tools as bridge,codex_runtime as runtime
from app.store import PG

def choice(name='',args=None,answer=''):
    return dict(tool=name,arguments=json.dumps(args or {}),answer=answer)

class Session:
    def __init__(self):
        self.calls=[]
        self.fail=False
        self.rows=[]
        for name,props in (
            ('study_submit','vehicle_id speeds_kmh parts idempotency_key'),
            ('study_plan','vehicle_id speeds_kmh parts'),
            ('profile_get','vehicle_id'),('view_set_mode','view_id mode'),('job_log','job_id'),
            ('job_cancel','job_id'),('external_preview','text'),('conversation_send','text')):
            schema={'properties':{k:{} for k in props.split()},'required':props.split()}
            self.rows.append(SimpleNamespace(name=name,inputSchema=schema,description='test'))
    async def list_tools(self,cursor=None):
        return SimpleNamespace(tools=self.rows[2:] if cursor else self.rows[:2],nextCursor=None if cursor else 'more')
    async def call_tool(self,name,args):
        self.calls.append((name,args))
        results={'study_plan':dict(counts=dict(new=1,cached=1,shared=0),total=2,series=[]),
                 'study_submit':dict(study_id='study-abcdef12345678',vehicle_id='gr86-zn8',counts=dict(new=1,cached=1,shared=0),total=2,series=[]),
                 'profile_get':dict(speed_mps=30,token='NO_CREDENTIAL',path='NO_PATH',url='NO_URL'),
                 'view_set_mode':dict(status='applied'),'job_log':dict(stage='solving',text='LOCAL_LOG')}
        return SimpleNamespace(isError=self.fail,structuredContent=results.get(name,{}),content=[])

class BridgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s=Session()
        self.c=dict(conversation_id='chat-test',vehicle_id='gr86-zn8',baseline='flow-gr86-001',
                    run_id='flow-gr86-001',messages=[],jobs=[])
        self.m=dict(id='one',text='查工况',calls=[])
        progress=patch.object(bridge,'progress')
        progress.start();self.addCleanup(progress.stop)

    async def run_turn(self,mode='codex',confirm=''):
        return await bridge.handle(self.s,self.c,self.m,'view-abcdefg',mode,confirm_turn=confirm)

    async def test_read_loop(self):
        self.c['messages']=[dict(id='old',text='LOCAL_HISTORY',reply='not sent')]
        with patch.object(runtime,'infer',side_effect=[choice('profile_get'),choice(answer='30 m/s')]) as mock:
            await self.run_turn()
            self.assertEqual(self.s.calls,[('profile_get',dict(vehicle_id='gr86-zn8'))])
            self.assertEqual(self.m['reply'],'30 m/s')
            data=mock.call_args.args[0]
            for token in ('LOCAL_HISTORY','NO_CREDENTIAL','NO_PATH','NO_URL','external_preview','conversation_send'):
                self.assertNotIn(token,data)
            self.assertIn('speed_mps',data)
            self.assertTrue(self.m['calls'][0]['ok'])

    async def test_confirmation_is_frozen_and_single_use(self):
        original={'speeds_kmh':[90,108],'parts':{}}
        # A model request checks vehicle mentions even before it produces a plan.
        with patch('app.vehicles.vehicle_list',return_value={'items':[]}), \
             patch.object(runtime,'infer',return_value=choice('study_submit',original)):
            await self.run_turn()
        self.assertEqual([n for n,d in self.s.calls],['study_plan'])
        self.c['messages'].append(self.m)
        self.m=dict(id='two',text='修改为 150 km/h',calls=[])
        await self.run_turn('local','one')
        self.assertEqual(self.s.calls[-1][0],'study_submit')
        self.assertEqual(self.s.calls[-1][1]['speeds_kmh'],[90,108])
        self.assertIn('idempotency_key',self.s.calls[-1][1])
        self.assertEqual(self.m['study_link']['vehicle_id'],'gr86-zn8')
        self.c['messages'].append(self.m)
        self.m=dict(id='three',text='再做一次',calls=[])
        with self.assertRaises(ValueError):await self.run_turn('local','one')
        self.assertEqual(len(self.s.calls),2)

    async def test_direct_is_local(self):
        with patch.object(runtime,'infer',side_effect=AssertionError('no cloud')):
            self.m['text']='/mcp job_log {"job_id":"job-test"}'
            await self.run_turn()
            self.assertIn('LOCAL_LOG',self.m['reply'])
            self.assertNotIn('LOCAL_LOG',str(self.m['calls']))
            self.assertEqual(self.m['job_link'],'job-test')

    async def test_no_override_or_recursion(self):
        for cmd in ['conversation_send {}','external_preview {}','job_cancel {"token":"fake"}',
                    'profile_get []','view_set_mode {"mode":"cp","view_id":"view-elsewhere"}',
                    'job_cancel {}','unlisted_tool {}','profile_get {"x":NaN}']:
            self.m['text']='/mcp '+cmd
            with self.assertRaises(ValueError):await self.run_turn('local')
        self.assertEqual(self.s.calls,[])

    async def test_view_is_bound(self):
        self.m['text']='/mcp view_set_mode {"mode":"mesh"}'
        await self.run_turn('local')
        self.assertEqual(self.s.calls[-1][1]['view_id'],'view-abcdefg')

    async def test_tool_failure(self):
        self.s.fail=True
        self.m['text']='/mcp profile_get'
        with self.assertRaises(ValueError):await self.run_turn('local')
        self.assertFalse(self.m['calls'][0]['ok'])

    async def test_read_does_not_repeat(self):
        with patch.object(runtime,'infer',return_value=choice('profile_get')):
            with self.assertRaises(ValueError):await self.run_turn()
        self.assertEqual(len(self.s.calls),1)

    def test_env(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':'secret','AERO_MODEL_KEY':'secret','CODEX_SESSION_ID':'sid','PGPASSWORD':'secret'}):
            self.assertFalse(set(runtime.environment())&{'OPENAI_API_KEY','AERO_MODEL_KEY','CODEX_SESSION_ID','PGPASSWORD'})
        self.assertIn('read-only',runtime.FLAGS)
        self.assertIn('--ephemeral',runtime.FLAGS)

    @unittest.skipUnless(PG,'V2 catalog')
    def test_coverage(self):
        from app import agent,views
        self.assertSetEqual(set(agent.OPS),bridge.ALLOWED|bridge.HOST_ONLY)
        self.assertFalse(bridge.CONFIRM & (bridge.VIEW|bridge.READ))
        self.assertEqual(len(bridge.ALLOWED),113)
        self.assertIn('vehicle_rig_save',bridge.CONFIRM)
        self.assertIn('view_set_lab',bridge.VIEW)
        self.assertTrue({'vehicle_response','engineering_preview'}<=bridge.READ)
        self.assertIn('compute_tune',bridge.CONFIRM)
        self.assertTrue({'region_report','drag_report','suspension_replay','performance_options','performance_curve',
                         'performance_plan','performance_batch','diagnostics_replay','device_preflight',
                         'device_result','study_budget'} <= bridge.READ)
        self.assertTrue({'performance_submit','device_submit'} <= bridge.CONFIRM)
        self.assertTrue({'training_plan','fleet_matrix','assembly_transfer','vehicle_calibrate'}<=bridge.READ)
        self.assertTrue({'compute_get','dataset_get'}<=bridge.READ)
        self.assertEqual(len(bridge.HOST_ONLY),11)
        self.assertFalse(bridge.ALLOWED&bridge.HOST_ONLY)

if __name__=='__main__':unittest.main()
