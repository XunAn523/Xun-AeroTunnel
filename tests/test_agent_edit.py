"""No jobs, browser or model traffic. Synthetic tool fixtures for the Codex assembly path."""
import unittest,json
from types import SimpleNamespace
from unittest.mock import patch,Mock
from app import agent_edit as edit,chat_tools as bridge
from app.spec import normalize,TEMPLATES

class Assembly(unittest.TestCase):
    def setUp(self):
        self.car={'vehicle_id':'car-synthetic','baseline_id':'flow-baseline','runs':[{'run_id':'flow-baseline'},{'run_id':'flow-modified'}]}
        self.ctx=dict(vehicle_id=self.car['vehicle_id'],run_id='flow-modified',parts=normalize({
            'front_canard':{'angle_deg':11},'rear_wing':{'span_mm':1520,'geometric_angle_deg':8}}))

    def plan(self,text,parts,**kw):
        return edit.configuration(text,self.ctx,dict(parts=parts,**kw),self.car)

    def test_patch(self):
        x=self.plan('保留尾翼，把前风刃改成左右各两片，计算并与当前方案对比',{'front_canard':{'count':2}})
        self.assertEqual(x['parts']['rear_wing'],self.ctx['parts']['rear_wing'])
        self.assertEqual(x['parts']['front_canard']['count'],2)
        self.assertEqual(x['parts']['front_canard']['angle_deg'],11)
        self.assertEqual(x['reference'],'flow-modified')
        self.assertFalse(x['preview'])
        self.assertIn('共 4 片',edit.describe(x))

    def test_shapes(self):
        for t,q in [('前风刃左右各两片',2),('两对前风刃',2),('前风刃总共4片',2),('改成每侧两片',2),('前风刃每边1片',1),
                    ('前风刃从每侧两片改成一对',1),('一对前风刃',1),('前风刃总共两片',1)]:
            with self.subTest(t=t):self.assertEqual(edit.quantity(t,{'count':1}),dict(side='both',count=q))
        self.assertEqual(edit.quantity('前风刃左侧两片',{}),dict(side='left',count=2))
        for bad in ['前风刃数量改为2','前风刃每侧3片','前风刃一片','前风刃前面三个','前风刃每侧两片再改成每侧一片']:
            with self.subTest(bad=bad),self.assertRaises(ValueError):edit.quantity(bad,{'count':1})

    def test_disabled_and_new(self):
        self.ctx.update(draft=normalize(dict(self.ctx['parts'],rear_diffuser={'fins':3})),disabled=['rear_diffuser'])
        x=self.plan('尾翼攻角改成 9 度',{'rear_wing':{'geometric_angle_deg':9}})
        self.assertEqual(x['parts']['rear_wing']['span_mm'],1520)
        self.assertTrue(x['preview'])
        self.assertEqual(x['disabled'],['rear_diffuser'])
        y=self.plan('把后扩散器导流片改成4片',{'rear_diffuser':{'fins':4}})
        self.assertEqual(y['disabled'],[])
        z=self.plan('拆掉前风刃',{},remove=['front_canard'])
        self.assertNotIn('front_canard',z['parts'])
        self.assertIn('rear_wing',z['parts'])

    def test_disallow_upscope(self):
        for text,parts in [('前风刃每侧两片',{'front_canard':{'count':1}}),
                 ('前风刃改为一对',{'rear_wing':{}}),('增加尾翼和前唇',{'rear_wing':{}}),
                 ('保留尾翼，改前风刃',{'rear_wing':{'span_mm':1350}}),
                 ('翼展改成2000mm',{'rear_wing':{'span_mm':2000}})]:
            with self.subTest(text=text),self.assertRaises(ValueError):self.plan(text,parts)
        with self.assertRaises(ValueError):self.plan('拆掉尾翼',{},remove=['front_canard'])
        with self.assertRaises(ValueError):self.plan('加尾翼',{'rear_wing':{}},force_recompute=True)
        with self.assertRaises(ValueError):self.plan('加尾翼',{'rear_wing':{}},reference='unrelated')

    def test_no_unrequested_fields(self):
        for t,fields in [('把前风刃改成每侧两片',{'count':2,'height_mm':350}),
                         ('把前风刃改成每侧两片',{'count':2,'angle_deg':9}),
                         ('把前风刃外伸改成150mm',{'extension_mm':170})]:
            with self.subTest(t=t),self.assertRaises(ValueError):self.plan(t,{'front_canard':fields})
        x=self.plan('尾翼翼展改为1.45米，攻角调到7度',{'rear_wing':{'span_mm':1450,'geometric_angle_deg':7}})
        self.assertEqual(x['parts']['rear_wing']['span_mm'],1450)
        self.assertEqual(x['parts']['rear_wing']['geometric_angle_deg'],7)
        self.assertTrue(edit.route('前风刃改为每侧两片并计算，不新增采样和训练任务',self.ctx))

    def test_multi_part_measurements(self):
        t='把尾翼翼展改为1.45米，攻角调到8度，再加一个后扩散器，导流片数量设为3，保留前风刃，只预览。'
        x=self.plan(t,{'rear_wing':{'span_mm':1450,'geometric_angle_deg':8},'rear_diffuser':{'fins':3}})
        self.assertEqual(x['parts']['front_canard'],self.ctx['parts']['front_canard'])
        self.assertTrue(x['preview'])
        self.assertEqual(x['parts']['rear_diffuser']['fins'],3)

    def test_named_reference(self):
        text='前风刃改为每侧两片并计算，和单尾翼版比较'
        with self.assertRaises(ValueError):self.plan(text,{'front_canard':{}})
        self.car['runs'].append(dict(run_id='flow-wing',parameters={'rear_wing':{}}))
        self.assertEqual(self.plan(text,{'front_canard':{}})['reference'],'flow-wing')
        self.car['runs'].append(dict(run_id='flow-other',parameters={'rear_wing':{}}))
        with self.assertRaises(ValueError):self.plan(text,{'front_canard':{}})

    def test_verb_scope(self):
        for t in ['加装尾翼','前风刃改成一对，不要计算','只预览，不求解','先别算','只建模']:
            self.assertEqual(edit.mode(t),'preview',t)
        for t in ['增加一对前风刃然后计算','提交计算','改好后跑风洞','改后自动入队','前风刃改为每侧两片，其他不变，计算并对比','保留尾翼不动并计算']:
            self.assertEqual(edit.mode(t),'solve',t)
        for t in ['计算并对比，只用已有结果','只复用已有结果，不新增求解']:
            self.assertEqual(edit.mode(t),'cached',t)
        for t in ['怎么调整前风刃数量','加装尾翼后能改善吗？','查询尾翼历史算例','加装尾翼并计算多车速','加装尾翼并在150 km/h下计算']:
            self.assertFalse(edit.route(t,self.ctx),t)

    def test_reconcile_stale_or_completed(self):
        c=dict(conversation_id='chat-1',active_revision_id='r1',run_id='flow-baseline')
        msg=dict(id='t1',reply='pending')
        c['messages']=[msg]
        args=self.plan('前风刃左右各一片并计算',{'front_canard':{}})
        edit.bind(c,msg,args,dict(stage='queued',job_id='j1',revision_id='r1',assembly_id='a1'))
        db=Mock()
        row=('chat-1.t1','j1','a1','flow-baseline','completed','flow-new','false','cmp','数据结论')
        for index in (1,2,3):
            x=list(row);x[index]='stale'
            db.execute.return_value.fetchall.return_value=[x]
            edit.reconcile(db,c)
            self.assertEqual(msg['reply'],'pending')
        db.execute.return_value.fetchall.return_value=[row]
        edit.reconcile(db,c)
        self.assertEqual(c['run_id'],'flow-new')
        self.assertEqual(msg['engineering_pair'],['flow-baseline','flow-new'])
        self.assertIn('数据结论',msg['reply'])
        self.assertEqual(c['comparison_id'],'cmp')
        # After a subsequent turn, the conversation metadata can already be
        # completed while the submitted message still stores a pending snapshot.
        msg['workflow']=dict(msg['workflow'],stage='queued',run_id=None);msg['reply']='pending'
        edit.reconcile(db,c)
        self.assertIn('数据结论',msg['reply'])

    def test_old_job_does_not_replace_newer_revision(self):
        msg=dict(id='t1',reply='pending')
        c=dict(conversation_id='chat',active_revision_id='new',run_id='old-tag',messages=[msg])
        edit.bind(c,msg,self.plan('增加尾翼并计算',{'rear_wing':{}}),dict(stage='queued',job_id='j1',revision_id='r1',assembly_id='a1'))
        db=Mock()
        db.execute.return_value.fetchall.return_value=[('chat.t1','j1','a1','flow-baseline','failed',None,'false',None,None)]
        edit.reconcile(db,c)
        self.assertIn('失败',msg['reply'])
        self.assertEqual(c['run_id'],'old-tag')
        self.assertNotIn('engineering_pair',msg)

class CodexFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.car=dict(name='test car',vehicle_id='car-registered',baseline_id='flow-baseline',runs=[{'run_id':'flow-baseline'},{'run_id':'flow-modified'}])
        self.ctx=dict(vehicle_id=self.car['vehicle_id'],run_id='flow-modified',reference='flow-baseline',
             parts=normalize({'rear_wing':{'span_mm':1510},'rear_diffuser':{'fins':3}}),disabled=['rear_diffuser'])
        self.c=dict(conversation_id='chat-test',vehicle_id=self.car['vehicle_id'],baseline='flow-baseline',run_id='flow-baseline',
                    jobs=[],active_revision_id='',history=[],messages=[])
        self.calls=[]
        for target,value in [('app.vehicles.vehicle_list',dict(items=[self.car])),('app.chat_tools.progress',None)]:
            m=patch(target,return_value=value)
            m.start();self.addCleanup(m.stop)

    async def list_tools(self,cursor=None):
        fields='vehicle_id parts disabled reference preview reuse_only idempotency_key'.split()
        return SimpleNamespace(nextCursor=None,tools=[
            SimpleNamespace(name='configuration_apply',description='apply',inputSchema={'properties':{k:{} for k in fields},'required':fields}),
            SimpleNamespace(name='template_list',description='templates',inputSchema={'properties':{}})])

    async def call_tool(self,name,args):
        self.calls.append((name,args))
        if name=='template_list':out=TEMPLATES
        elif name=='configuration_apply':
            out=dict(revision_id='design-new-r0',assembly_id='asm-mock',compare_to=args['reference'],stage='preview')
            if not args['preview']:
                out.update(job_id='job-mock',stage='queued')
                if args['reuse_only']:out.update(cached=True,stage='completed',run_id='flow-cached',comparison_id='cmp',conclusion='前轴下压力 +18 N')
        else:raise AssertionError(name)
        return SimpleNamespace(isError=False,structuredContent=out)
    async def turn(self,text,plan=None):
        msg=dict(id='m'+str(len(self.c['messages'])),text=text,calls=[])
        choice=dict(tool='configuration_apply',arguments=json.dumps(plan or {}),answer='')
        with patch.object(bridge.codex_runtime,'infer',return_value=choice) as infer:
            await bridge.handle(self,self.c,msg,'view-testing','codex',self.ctx)
        self.c['messages'].append(msg)
        return msg,infer
    async def test_complete(self):
        msg,_=await self.turn('保留尾翼，前风刃每侧增加到 2 片，计算后和当前方案对比',dict(parts={'front_canard':{'count':2}}))
        self.assertEqual([n for n,a in self.calls],['template_list','configuration_apply'])
        args=self.calls[-1][1]
        self.assertFalse(args['preview']);self.assertFalse(args['reuse_only'])
        self.assertEqual(args['parts']['rear_wing']['span_mm'],1510)
        self.assertEqual(args['parts']['front_canard']['count'],2)
        self.assertEqual(args['disabled'],['rear_diffuser'])
        self.assertEqual(args['reference'],'flow-modified')
        self.assertTrue(args['idempotency_key'].startswith('agent-'))
        self.assertEqual(self.c['jobs'],['job-mock'])
        self.assertNotIn('proposal',msg)
        self.assertEqual(msg['job_link'],'job-mock')
        self.assertEqual(msg['workflow']['assembly_id'],'asm-mock')
    async def test_ask_then_preview(self):
        ask,infer=await self.turn('把前风刃数量改到2')
        self.assertIn('edit_question',ask);self.assertFalse(self.calls);infer.assert_not_called()
        msg,_=await self.turn('每侧两片',dict(parts={'front_canard':{'count':2}}))
        self.assertTrue(self.calls[-1][1]['preview'])
        self.assertEqual(msg['workflow']['stage'],'preview')
        self.assertFalse(self.c['jobs'])
    async def test_ask_then_solve(self):
        ask,_=await self.turn('前风刃数量改为2并计算')
        self.assertIn('edit_question',ask)
        msg,_=await self.turn('左右各一片',dict(parts={'front_canard':{'count':1}}))
        self.assertEqual(msg['workflow']['stage'],'queued')
    async def test_stale_followup(self):
        await self.turn('前风刃数量改为2并计算')
        self.ctx['parts']['rear_wing']['span_mm']=1550
        with self.assertRaisesRegex(ValueError,'已.*变化'):await self.turn('每侧两片')
        self.assertFalse(self.calls)
    async def test_ask_for_compute_scope(self):
        self.assertTrue(edit.route('给GR86加尾翼计算下压力',self.ctx))
        m,_=await self.turn('增加一对前风刃，对比下压力变化')
        self.assertIn('edit_question',m);self.assertFalse(self.calls)
        m,_=await self.turn('只预览',dict(parts={'front_canard':{}}))
        self.assertEqual(m['workflow']['stage'],'preview')
        self.assertFalse(self.c['jobs'])

    async def test_cached(self):
        m,_=await self.turn('加装一对前风刃并计算，只用已有结果',dict(parts={'front_canard':{'count':1,'side':'both'}}))
        self.assertTrue(self.calls[-1][1]['reuse_only'])
        self.assertEqual(self.c['run_id'],'flow-cached')
        self.assertIn('前轴下压力',m['reply'])
        self.assertEqual(m['engineering_pair'],['flow-baseline','flow-cached'])
    async def test_model_cannot_force_or_expand(self):
        m,_=await self.turn('加装一对前风刃',dict(parts={'front_canard':{}},force_recompute=True))
        self.assertIn('edit_question',m)
        self.assertEqual([n for n,_ in self.calls],['template_list'])

if __name__=='__main__':unittest.main()

