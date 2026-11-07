"""Install ONLY into the current user's dedicated prefix, no apt upgrade/driver install."""
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,time
from pathlib import Path
from urllib.parse import urlparse

root=Path.home()/'aero-gpu'
packages=json.loads(Path(__file__).with_name('packages.json').read_text())
def fetch(name):
    spec=packages[name]
    url=spec['url']
    if (urlparse(url).hostname not in {'archive.ubuntu.com','developer.download.nvidia.com'}
        or not url.startswith('https://') or name!=Path(name).name or not name.endswith('.deb')):
        raise ValueError(name)
    p=root/'downloads'/name
    for attempt in range(5):
        if p.is_file() and p.stat().st_size>=spec['size']:
            with p.open('rb') as fp:h=hashlib.file_digest(fp,'sha256').hexdigest()
            if h!=spec['sha256']:raise ValueError('Checksum mismatch: '+name)
            print('Verified',name,flush=True)
            return p
        if attempt<4:
            subprocess.run(['curl','-fsSL','-C','-','--connect-timeout','20','--max-time','1200','-o',p,url])
            time.sleep(.1)
    raise RuntimeError(name)

if __name__=='__main__':
    (root/'downloads').mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(3) as pool:
        for path in pool.map(fetch,packages):
            subprocess.run(['dpkg-deb','-x',path,root/'prefix'],check=True)
