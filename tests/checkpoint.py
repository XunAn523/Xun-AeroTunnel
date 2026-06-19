"""Use an isolated test queue to clone a verified mesh and stop BEFORE starting MPI."""
from app import worker,store
from app.tools import *
from tempfile import TemporaryDirectory
from unittest.mock import patch

def run():
    j=job_get('job-dd677fe32fe94c')
    assert j['stage']=='mesh_ready' and j.get('checkpoint')
    d=get('revision',j['revision_id']);a=get('assembly',d['assembly_id'])
    with TemporaryDirectory() as folder,patch.object(store,'DB',Path(folder)/'queue.sqlite'):
        setup()
        for kind,key,v in [('job',j['job_id'],j),('revision',j['revision_id'],d),('assembly',a['assembly_id'],a)]:
            put(kind,key,v)
        trial=run_submit(a['assembly_id'],d['revision_id'])
        assert trial['stage']=='queued'
        assert worker.ready_mesh(trial)==j['run_id']
        assert worker.ready_mesh({**trial,'force_recompute':True}) is None
        record=worker.job_update
        def guard(jid,**fields):
            if fields.get('stage')=='solving':raise worker.Cancelled
            return record(jid,**fields)
        with patch.object(worker,'job_update',guard):
            worker.run_job(trial)
        actual=job_get(trial['job_id'])
        print(actual)
        assert actual['stage']=='cancelled'
        copy=WSROOT/actual['run_id'];src=WSROOT/j['run_id']
        assert copy!=src and not (copy/'0/U').exists()
        assert decode(copy/'part_checks.json')==j['checks']
        for file in ('points','faces','owner','neighbour','boundary'):
            k='constant/polyMesh/'+file
            assert sha(src/k)==sha(copy/k)
        print('PASS checkpoint clone, wall re-audit and stop before MPI')
if __name__=='__main__':run()