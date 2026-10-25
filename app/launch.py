"""Start the local application without keeping a console window open."""
from app.store import *
import sys,webbrowser,urllib.request
def health():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(HOST+'/health',timeout=3) as r:
            data=json.load(r)
            if data.get('project')=='XunAeroTunnel':
                if not PG and data.get('api',1)==1:return True
                if PG and data.get('api')==2 and {'conversation_list','folder_create','knowledge_search','case_list','run_submit'}<=set(data['capabilities']):return True
    except OSError:return False
    raise RuntimeError('Port already in use')
def launch():
    if PG:
        from app.infra import up
        up()
        from app.infra import migrate_if_needed
        migrate_if_needed()
        from app.objects import ready
        for _ in range(20):
            if ready():break
            time.sleep(.65)
        else:print("Object storage offline. Only verified stored results are available.")
    setup()
    if not health():
        if stopping():raise RuntimeError('The service is stopping. Try again in a few seconds.')
        with open(DATA/'server.log','ab') as log:
            p=subprocess.Popen([sys.executable,'-m','app.server'],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=0x8000000)
        for _ in range(75):
            time.sleep(.35)
            if health():break
            if p.poll() is not None:break
        if not health():raise RuntimeError('Open local-data/server.log to inspect startup failure.')
    print(HOST)
    if '--no-browser' not in sys.argv:webbrowser.open(HOST)
if __name__=='__main__':launch()
