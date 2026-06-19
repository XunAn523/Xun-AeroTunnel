"""Publish a result to the workbench only after the independent archive audit."""
from app.spec import *
import sys,re
def certify(tag):
    if not re.fullmatch(r'cayman-[a-z0-9_]{8}',tag) or tag==BASE:raise ValueError('Variant only')
    folder=RESULTS/tag
    if not __debug__:raise RuntimeError('Run without -O')
    from tools.verify_stock import check
    from app import results
    manifest=sha(folder/'checksums.json')
    check(tag)
    if manifest!=sha(folder/'checksums.json'):raise ValueError('Manifest changed during inspection')
    if results.verify(tag,allow_pending=True)['profile']!=results.verify(BASE)['profile']:raise ValueError('INCOMPARABLE_RUNS')
    cert=DATA/'verified';cert.mkdir(parents=True,exist_ok=True)
    encode(cert/(tag+'.json'),{'run_id':tag,'manifest':manifest,'recipe':recipe(),'case_hash':decode(folder/'checksums.json')['case.zip'],'verified':True})
if __name__=='__main__':certify(sys.argv[1])