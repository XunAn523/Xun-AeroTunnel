"""Local V2 integration tests. Queue writes are isolated in an uncommitted transaction."""
import contextlib,os,unittest,uuid
from unittest.mock import patch
from app import store,results
if store.PG:
    from app import database,pgstore,vehicles
    from app.spec import BASE,ROOT,decode

@unittest.skipUnless(store.PG,'V2 PostgreSQL only')
class VehicleTests(unittest.TestCase):
    def test_specs(self):
        spec=decode(ROOT/'model/Toyota_GR86_ZN8/spec.json')
        for change in (dict(front='+Y'),dict(length_mm=-1),dict(overhang_mm=20),dict(source='file:///disk'),dict(name='<x>'),dict(tyre_mm=float('nan'))):
            with self.assertRaises(ValueError):vehicles.VehicleSpec.model_validate(dict(spec,**change))
        self.assertEqual(vehicles.VehicleSpec.model_validate(spec).wheelbase_mm,2575)
        self.assertFalse(results.imported('flow-../file'))
        self.assertFalse(results.imported('flow-x/other'))
    def test_queue_rollback(self):
        ids=['car-'+uuid.uuid4().hex[:18] for _ in range(2)]
        with database.sql(True) as c, c.transaction(force_rollback=True):
            @contextlib.contextmanager
            def conn(*args,**kwargs):yield c
            with patch.object(vehicles,'sql',conn),patch.object(pgstore,'sql',conn),patch.object(store,'sql',conn):
                for vid in ids:
                    c.execute("""insert into vehicle(id,name,spec,geometry)
                                    values(%s,'queue test','{}','{}')""",(vid,))
                key=uuid.uuid4().hex
                jobs=vehicles.vehicle_batch(ids,key)['items']
                self.assertEqual([j['vehicle_id'] for j in jobs],ids)
                self.assertTrue(all(j['stage']=='queued' for j in jobs))
                self.assertEqual(vehicles.vehicle_batch(ids,key)['items'],jobs)
                with self.assertRaisesRegex(ValueError,'CONFLICT'):vehicles.vehicle_batch(ids[::-1],key)
                self.assertTrue(vehicles.vehicle_solve(ids[0])['deduplicated'])
                for j in jobs:
                    self.assertEqual(store.cancel(j['job_id'])['stage'],'cancelled')
        with database.sql() as c:
            self.assertEqual(c.execute('select count(*) from vehicle where id=any(%s)',(ids,)).fetchone()[0],0)
    def test_cayman(self):
        base=vehicles.vehicle_solve(vehicles.STOCK)
        self.assertTrue(base['cached'])
        self.assertAlmostEqual(base['values']['down_N'],-344.124146,places=5)
        with self.assertRaises(ValueError):vehicles.vehicle_compare([BASE,BASE])
        with self.assertRaises(ValueError):vehicles.vehicle_compare([BASE,'flow-absent'])
    def test_gr86(self):
        info=vehicles.vehicle_get(vehicles.GR)
        self.assertEqual(info['geometry']['wheelbase_m'],2.575)
        self.assertEqual(info['geometry']['area_m2'],1.96245475)
        self.assertEqual(vehicles.restore(vehicles.GR),info['geometry'])
        tag=next(x for x in vehicles.vehicle_list()['items'] if x['vehicle_id']==vehicles.GR)['baseline_id']
        if not tag:self.skipTest('GR86 is still solving')
        stats=vehicles.vehicle_compare([BASE,tag])
        row=stats['rows'][1];val=row['values']
        self.assertAlmostEqual(val['front_down_N']+val['rear_down_N'],val['down_N'])
        self.assertAlmostEqual(val['down_N'],-540*row['area_m2']*val['Cl'],places=5)
        self.assertAlmostEqual(val['front_down_N'],val['down_N']/2-val['pitch_Nm']/2.575,places=6)
        self.assertAlmostEqual(row['delta']['down_N'],val['down_N']-stats['rows'][0]['values']['down_N'])
        self.assertEqual(len(list(results.rows(tag))),1000)
        self.assertTrue(results.verify(tag,True)['valid'])
        for query in ['GR86 和 Cayman 各自下压力是多少','多车对比','这台车与 Cayman 对比']:
            text,refs=vehicles.car_answer({'run_id':tag},query)
            self.assertEqual({r['run_id'] for r in refs},{BASE,tag})
            self.assertIn(f"{val['down_N']:+.2f} N",text)
        self.assertIsNone(vehicles.car_answer({'run_id':tag},'加装尾翼'))
        selection=dict(run_id=BASE,vehicle_id=vehicles.STOCK)
        vehicles.select_for_edit(selection,'给 GR86 加尾翼')
        self.assertEqual(selection['baseline'],tag)
        self.assertEqual(selection['vehicle_id'],vehicles.GR)
        self.assertEqual(selection['active_revision_id'],'')
if __name__=='__main__':unittest.main()
