"""Read-only regressions on the frozen fleet, forced rollback for new metadata."""
import contextlib,csv,itertools,json,unittest
from unittest.mock import patch
from app import projects,diagnostics,garage,engineering,objects,vehicles,pgstore,fleet,spec,center
from app.store import sql,all_of

class Phases(unittest.TestCase):
    def test_coverage(self):
        rows=fleet.directory()
        self.assertEqual(len(rows),15)
        self.assertTrue(all(x['warning'] for x in rows))
        counts=[0,0,0];flips=[]
        for a,b in itertools.combinations(rows,2):
            ab=diagnostics.assess(a,b);ba=diagnostics.assess(b,a)
            if a['vehicle_id']!=b['vehicle_id']:
                counts[2]+=1;self.assertIsNone(ab['delta'])
            elif a['speed_kmh']!=b['speed_kmh']:
                counts[1]+=1;self.assertIsNone(ab['delta'])
            else:
                counts[0]+=1
                self.assertFalse(ab['reason'])
                for field in ('front_down_N','rear_down_N','drag_N'):
                    m=ab['metrics'][field]
                    self.assertAlmostEqual(m['delta'],-ba['delta'][field])
                    self.assertAlmostEqual(m['delta'],sum(m['halves'])/2)
                    if m['judgement']=='方向不稳定':flips.append(field)
        self.assertEqual(counts,[24,37,44]);self.assertEqual(flips,['drag_N'])

    def test_quality(self):
        ids=['cayman-dpnz8f04','cayman-l_k0qul9']
        data=diagnostics.read(*ids);a,b,d=[data[k] for k in ('reference','candidate','diagnostic')]
        self.assertEqual([round(n,2) for n in d['metrics']['drag_N']['halves']],[.98,-.08])
        self.assertIn('净升力',d['conclusion'])
        self.assertIsNone(diagnostics.assess(dict(a,source_sha256='new'),b)['delta'])
        self.assertIsNone(diagnostics.assess(dict(a,backend_hash='other'),b)['delta'])
        self.assertEqual(diagnostics.assess(a,dict(b,windows=[]))['metrics']['drag_N']['halves'],[])
        with patch.object(engineering,'mapping',side_effect=ValueError('unavailable')):
            report=engineering.report(*ids)
            self.assertTrue(report['pressure_error']);self.assertEqual(report['delta'],d['delta'])
        with patch.object(engineering,'mapping',return_value=dict(regions={'前':dict(coverage=.2)})):
            self.assertEqual(engineering.report(*ids)['pressure']['low_coverage'],['前'])
        snap=center.snapshot(limit=500,detail_id='')
        self.assertEqual(len(snap['items']),18)
        self.assertFalse(any(r['timeline'] or r['vehicle_id'] in ['unknown','conflict'] for r in snap['items']))

    def test_profiles(self):
        profiles={v['vehicle_id']:v['profile'] for v in vehicles.vehicle_list()['items']}
        self.assertEqual(len(profiles),2)
        for v,p in profiles.items():
            self.assertEqual(len(p['wheel_boxes']),4);self.assertTrue(p['source_sha256'])
            self.assertAlmostEqual(p['rear_center'][0]-p['front_center'][0],p['wheelbase_m'],places=3)
        for length,height in [(5.4,1.3),(4.35,1.82)]:
            wheels={ax+side:dict(radius_m=r,width_m=.24,center_m=[x,y,r]) for ax,x,r in [('f',-1.3,.3),('r',1.4,.36)] for side,y in [('l',-.8),('r',.8)]}
            p=garage.profile('fixture',{},dict(actual_m=dict(length=length,height=height),wheels=wheels,wheelbase_m=2.7))
            self.assertEqual(p['wheel_boxes']['rl'][1][2],.72)
            self.assertFalse(p['fixed'])
        rows=all_of('assembly')+all_of('revision')
        self.assertEqual(len(rows),30)
        for entry in rows:
            cfg=entry.get('active',entry['parts']);vid=entry.get('vehicle_id')
            key=spec.fitted_id(vid,vehicles.vehicle_get(vid)['geometry']['stl_sha256']['body'],cfg,entry['baseline']) if vid else spec.assembly_id(cfg)
            self.assertEqual(key,entry['assembly_id'])
            self.assertEqual(spec.from_instances(spec.instances(cfg))[0],spec.normalize(cfg))

    def test_instances(self):
        cfg=spec.normalize(dict(front_canard=dict(side='left'),front_canard__b=dict(side='right')))
        items=spec.instances(cfg,['front_canard__b'])
        self.assertEqual(spec.from_instances(items[::-1]),(cfg,['front_canard__b']))
        self.assertRaises(ValueError,spec.from_instances,[items[0],items[0]])
        self.assertRaises(ValueError,spec.normalize,{'front_canard__../bad':{}})
        self.assertRaises(ValueError,spec.normalize,{'rear_wing__'+str(i):{} for i in range(33)})
        self.assertTrue(spec.extended(cfg))
        self.assertEqual(spec.assembly_id(cfg),spec.assembly_id(dict(reversed(list(cfg.items())))))

    def test_replay(self):
        example=projects.review(dict(example=True,mode='previous'))
        self.assertEqual([example[k] for k in ('available','missing','comparable')],[11,19,4])
        rows=[x for x in example['rows'] if x['changes']==['新增 front_canard']]
        self.assertEqual([round(x['diagnostic']['delta']['front_down_N'],2) for x in rows],[18.85,42.63])
        self.assertFalse(rows[1]['diagnostic']['metrics']['rear_down_N']['loads_pass'][0])
        more=projects.review({})
        self.assertEqual([more[k] for k in ('available','missing')],[15,35])
        self.assertFalse(more['submitted'])
        self.assertEqual(projects.review(example['selection'])['rows'],example['rows'])
        self.assertGreaterEqual(max(len(projects.changes(a,b)) for a,b in itertools.combinations(more['runs'].values(),2)
            if a['vehicle_id']==b['vehicle_id'] and len(a['parameters'])==len(b['parameters'])==3),6)

    def test_local_chat(self):
        from app.retrieval import answer
        question={'text':'用已有数据对比所有车型增加前风刃后的前后轴变化'}
        self.assertTrue(answer({},question))
        self.assertIn('方向不稳定',question['reply']);self.assertIn('+42.63',question['reply'])
        self.assertEqual(len(question['citations']),6)
        self.assertEqual(question['plan']['action'],'answer')

    def test_isolated_versions(self):
        arg=projects.review(dict(example=True,mode='previous'))['selection']
        from app.store import uid
        key=uid('test')
        with sql() as c, c.transaction(force_rollback=True),patch.object(pgstore,'sql',side_effect=lambda *a:contextlib.nullcontext(c)),patch.object(objects.s3,'put_object',side_effect=AssertionError('no writes')):
            kit=garage.save('gr86-zn8','test',dict(front_canard={},front_canard__b=dict(side='right')),['front_canard__b'],{'front_canard':'front'},['front_canard'],key+'kit')
            self.assertEqual(kit['items'][1]['enabled'],False)
            args=('<P13>',arg,'<notes>','',0,key)
            head=projects.save(*args);pid=head['project_id']
            self.assertEqual(projects.save(*args),head)
            projects.save('次版',arg,'',pid,1,key+'2')
            self.assertRaisesRegex(ValueError,'STALE',projects.save,'旧版',arg,'',pid,1,key+'3')
            projects.archive(pid,2,True,key+'4')
            older=projects.load(pid,1)
            self.assertTrue(older['archived']);self.assertEqual(older['latest'],2)
            self.assertEqual(older['unavailable'],[])
            self.assertIn('&lt;notes&gt;',projects.export(older,'html').decode())
            self.assertIn('方向不稳定',projects.export(older,'html').decode())
            self.assertEqual(json.loads(projects.export(older,'json'))['version'],1)
            csvrows=list(csv.reader(projects.export(older,'csv').decode('utf-8-sig').splitlines()))
            self.assertEqual(len(csvrows),31);self.assertEqual(len(set(map(len,csvrows))),1)
            with patch.object(objects,'register',return_value='fixture'):
                self.assertEqual(projects.publish(pid,1,'html')['url'],'/engineering-file/fixture')
            with patch.object(objects.s3,'head_object',side_effect=RuntimeError('offline')):
                self.assertEqual(len(projects.load(pid,1)['unavailable']),11)
            with patch.object(projects,'directory',return_value=[]):
                self.assertEqual(projects.load(pid,1)['runs'],older['runs'])
            projects.archive(pid,2,False,key+'5')
        self.assertIsNone(pgstore.get('engineering_head',pid,missing=True))
        self.assertIsNone(pgstore.get('assembly_kit',kit['kit_id'],missing=True))
