"""Reuse an archived part, with an uncommitted library registration and no runner jobs."""
import contextlib,json,unittest
from unittest.mock import patch
from app import objects,custom,pgstore
from app.spec import ASSEMBLIES,DATA,ROOT,sha
from app.store import sql

class Library(unittest.TestCase):
    def test_import_and_preview(self):
        source=ASSEMBLIES/'asm-1113a079becd7725/rear_wing.stl'
        h=sha(source)
        cache=DATA/'custom-parts'/(h+'.stl')
        existed=cache.exists()
        folder=ROOT/'work/p101112';folder.mkdir(exist_ok=True,parents=True)
        with sql() as c:
            self.assertEqual(c.execute("select state from blob where sha=%s",(h,)).fetchone(),('ready',))
            objects.verify(h)
            try:
                # Same existing MinIO object. Force rollback even on a successful test.
                with c.transaction(force_rollback=True),patch.object(objects,'sql',side_effect=lambda:contextlib.nullcontext(c)),\
                     patch.object(custom,'put',side_effect=lambda k,i,d:pgstore.put(k,i,d,c)),\
                     patch.object(custom,'get',side_effect=lambda k,i:pgstore.get(k,i,c)),\
                     patch.object(objects.s3,'put_object',side_effect=AssertionError('Unexpected object write')):
                    item=custom.register(source.read_bytes(),'archived-wing.stl')
                    self.assertEqual(item['sha256'],h)
                    for vid in ('cayman-987-2','gr86-zn8'):
                        parts=dict(custom_stl=dict(artifact_id=item['artifact_id'],sha256=h,units='m'))
                        data=custom.preview(vid,parts)
                        self.assertTrue(data['valid'],data.get('error'))
                        self.assertTrue(data['triangles'])
                        self.assertEqual(sha(cache),h)
                        (folder/(vid+'-uploaded.json')).write_text(json.dumps(data))
            finally:
                if not existed and cache.exists() and sha(cache)==h:cache.unlink()
