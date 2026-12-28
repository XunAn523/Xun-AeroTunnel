"""Run with the application venv. No solver, GPU or live server needed."""
import unittest,tempfile,os,math
from pathlib import Path
os.environ['AERO_V2']='off'
from app import store,results,tools,agent,views
from app.spec import *
from app.agent import parse

class TestWorkbench(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        old=store.DB;self.addCleanup(setattr,store,'DB',old)
        store.DB=Path(d.name)/'workbench.sqlite';store.setup()

    def test_units(self):
        for prompt in ['翼展 1.4 米、攻角 6 度的尾翼','尾翼翼展140厘米，角度6°','加个1400mm的尾翼，6°','尾翼安装高度345mm，弦长300，翼展 1400，攻角 +6°']:
            self.assertEqual(assembly_id(parse(prompt)['parts']),assembly_id(WING))
        self.assertEqual(parse('加个尾翼，纵向偏移 -20mm')['parts']['rear_wing']['offset_mm'],-20)
        self.assertEqual(parse('尾翼攻角负3度')['parts']['rear_wing']['geometric_angle_deg'],-3)
        self.assertEqual(parse('把翼展改成 1.5 米，攻角改到 8 度',WING)['parts']['rear_wing']['span_mm'],1500)
        self.assertEqual(parse('只看网格，暂时别算',WING)['action'],'mode')

    def test_chat_branches(self):
        self.assertEqual(parse('增加两对前风刃')['mode'],'preview')
        self.assertEqual(parse('增加两对前风刃')['parts']['front_canard']['count'],2)
        self.assertEqual(parse('安装一对前风刃并计算')['mode'],'solve')
        with self.assertRaises(ValueError):parse('把前风刃数量改为2')
        for behavior in ('不要求解','只预览','先不算','不计算','不用算','只建模'):
            self.assertEqual(parse('加个尾翼，'+behavior)['mode'],'preview')
        self.assertEqual(parse('攻角改成 8°，只建网，不求解',WING)['mode'],'mesh')
        self.assertEqual(parse('生成求解网格',WING)['mode'],'mesh')
        self.assertEqual(parse('只看车底后轴附近',WING)['x_m'],1.2)
        self.assertEqual(parse('前风刃，左侧，纵向位置 -1900 mm')['parts']['front_canard']['position_x_mm'],-1900)
        self.assertTrue(parse('三件分别装在原车上比一下')['separate'])
        self.assertEqual(len(parse('原车上加尾翼、后扩散器和一对前风刃')['parts']),3)
        self.assertEqual(parse('在车尾安装一片翼',advice={'intent':'add','parts':['rear_wing']})['parts'],WING)
        self.assertEqual(parse('取消任务')['action'],'cancel')

    def test_reject(self):
        for p in ('前铲','尾翼攻角 32°','翼展 1.4 的尾翼','双层尾翼','移除尾翼并恢复上一版','把尾翼去掉，恢复到上一个版本','120km/h加装尾翼','尾翼弦长6°','不要加尾翼','翼展10英尺的尾翼','尾翼6度到8度','前风刃高度500mm','后扩散器出口高度350mm，角度9°'):
            with self.subTest(p=p),self.assertRaises(ValueError):parse(p)
        for n in ({'filename':'H:/file.stl'},{'span_mm':True},{'height_mm':'345'},{'chord_mm':float('nan')},{'endplates':1}):
            with self.assertRaises(ValueError):normalize({'rear_wing':n})
        for path in ('../foo','../'+BASE,'C:/','cayman-aaaaaaa*'):
            with self.assertRaises(ValueError):results.path(path)

    def test_diffuser(self):
        self.assertEqual(normalize({'rear_diffuser':{'entry_x_mm':1600,'exit_height_mm':200+460*math.tan(math.radians(12))}}),normalize({'rear_diffuser':{}}))
        self.assertEqual(parse('后扩散器，长度450 mm、上扬角 14°、导流片 3')['parts']['rear_diffuser']['fins'],3)
        with self.assertRaises(ValueError):normalize({'rear_diffuser':{'entry_x_mm':1650,'length_mm':460}})
        self.assertEqual(assembly_id({'front_canard':{'position_x_mm':-1891}}),assembly_id({'front_canard':{}}))

    def test_revision_and_queue(self):
        d=tools.design_create(name='翼',idempotency_key='first')
        self.assertEqual(tools.design_create(name='翼',idempotency_key='first'),d)
        with self.assertRaisesRegex(ValueError,'IDEMPOTENCY_CONFLICT'):tools.design_create(name='x',idempotency_key='first')
        k=d['design_id'];wing=tools.part_add(k,0,'rear_wing')
        with self.assertRaisesRegex(ValueError,'STALE_REVISION'):tools.part_remove(k,0,'rear_wing')
        other=tools.part_update(k,1,'rear_wing',{'geometric_angle_deg':8})
        self.assertNotEqual(wing['assembly_id'],other['assembly_id'])
        self.assertEqual(tools.design_get(revision_id=wing['revision_id']),wing)
        store.put('assembly',other['assembly_id'],other)
        j=tools.run_submit(other['assembly_id'],mode='mesh')
        duplicate=tools.run_submit(other['assembly_id'],mode='mesh')
        self.assertTrue(duplicate['deduplicated'])
        self.assertEqual(duplicate['job_id'],j['job_id'])
        self.assertEqual(tools.job_cancel(j['job_id'])['stage'],'cancelled')
        self.assertEqual(store.job_update(j['job_id'],stage='completed')['stage'],'cancelled')
        with self.assertRaisesRegex(ValueError,'STALE_REVISION'):tools.run_submit(other['assembly_id'],wing['revision_id'])

    def test_evidence(self):
        self.assertTrue({'job_progress','job_log','study_plan','study_submit','study_list','study_get','study_control'}<=tools.OPS.keys())
        additional={'compute_tune','engineering_preview','vehicle_response','vehicle_rig_get','vehicle_rig_save','view_set_lab'}
        self.assertTrue(additional<=tools.OPS.keys())
        self.assertEqual(len(tools.OPS.keys()-additional),57)
        # Isolate report output from the live V2 comparison directory.
        import shutil
        self.addCleanup(setattr,results,'DATA',results.DATA)
        tmp=store.DB.parent
        shutil.copytree(results.DATA/'verified',tmp/'verified')
        results.DATA=tmp
        self.assertTrue({'compute_get','dataset_get'}<=tools.OPS.keys())
        a=results.compare(BASE,BASE)
        self.assertTrue(all(n==0 for n in a['delta'].values()))
        self.assertEqual(round(tools.station_get(0)['mean_speed_mps'],2),31.73)
        m=results.summary(BASE);self.assertEqual(len(m['underbody']['stations']),7)
        old=[f.parent.name for f in RESULTS.glob('cayman-*/summary.json') if 'variant' not in decode(f) and f.parent.name!=BASE and results.FILTER.fullmatch(f.parent.name)]
        self.assertTrue(old)
        for tag in old:
            with self.assertRaises(ValueError):results.compare(BASE,tag)
        b=next(x['run_id'] for x in results.runs() if x['assembly_id']==assembly_id(WING))
        c=results.compare(BASE,b)
        self.assertIn('仍有',c['explanation'])
        self.assertAlmostEqual(173.51,c['delta']['down_N'],places=2)
        for d in (c['A'],c['B'],c['delta']):
            self.assertAlmostEqual(d['front_down_N']+d['rear_down_N'],d['down_N'],places=6)
        self.assertEqual(len(c['stations']),7)
        self.assertFalse(any(r['engineering_release'] for r in c['proof']))

if __name__=='__main__':unittest.main()