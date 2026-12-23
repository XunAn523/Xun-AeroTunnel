"""Read board-level telemetry during confirmation, without polling the CFD process."""
import argparse,csv,subprocess,time
from pathlib import Path

def capture(log,output,timeout):
    deadline=time.monotonic()+timeout
    with output.open('x',newline='',encoding='utf8') as fp:
        writer=csv.writer(fp)
        writer.writerow(['unix_time','run','backend','board_MiB','board_gpu_percent','board_W'])
        while time.monotonic()<deadline:
            rows=log.read_text().splitlines() if log.exists() else []
            if sum(r.startswith('DONE ') for r in rows)==4 or any('Traceback' in r for r in rows):return
            if rows and rows[-1].startswith('START '):
                tag,engine=rows[-1].split()[1:3]
                out=subprocess.check_output(['nvidia-smi','-i','0','--query-gpu=memory.used,utilization.gpu,power.draw',
                    '--format=csv,noheader,nounits'],text=True,timeout=5)
                writer.writerow([round(time.time(),3),tag,engine,*[s.strip() for s in out.split(',')]])
                fp.flush()
            time.sleep(2)
    raise TimeoutError('Monitoring limit reached')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('log',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--timeout',type=int,default=900)
    a=p.parse_args()
    capture(a.log,a.output,a.timeout)
