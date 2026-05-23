"""Windows launcher for the archived XunAeroTunnel CFD pilot."""
import argparse
import re
import subprocess
import sys
from pathlib import Path
root=Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument('--case',choices=['underbody','stock','layered','coarse'],default='underbody')
p.add_argument('--check-only',action='store_true')
args=p.parse_args()
tag=dict(underbody='cayman-qv8oi07i',stock='cayman-lsv1ipbs',layered='cayman-oMriZpWU',coarse='cayman-k1kvo_ro')[args.case]
setup='source /usr/lib/openfoam/openfoam2412/etc/bashrc && python3 -u tools/replay.py '+tag
if args.check_only:setup+=' --check-only'
cmd=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(root),'--exec','bash','-c',setup]
done=None
with subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True,encoding='utf8',errors='replace') as job:
    for line in job.stdout:
        print(line,end='',flush=True)
        hit=re.fullmatch(r'DONE /home/aero/aero-runs/(cayman-[0-9a-z_]{8})',line.strip())
        if hit:done=hit[1]
    code=job.wait()
if code: raise SystemExit(code)
if not args.check_only:
    if not done: raise ValueError('No reconstructed result')
    script='tools/stock_report.py' if args.case in ('stock','underbody') else 'tools/report_cayman.py'
    subprocess.run([sys.executable,str(root/script),done],check=True)
