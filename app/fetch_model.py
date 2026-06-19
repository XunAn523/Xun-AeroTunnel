"""Optional installer. Installs only a pinned set of licensed data files, no remote Python."""
from app.spec import DATA,sha
import subprocess
from concurrent.futures import ThreadPoolExecutor
source='https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/resolve/989aa7980e4cf806f80c7fef2b1adb7bc71aa306/'
checks={
    'config.json':'98d2ff8cc47488d08a2b0b3acf4eb99ef210779b42bd48605f6b8e36acdbf670',
    'generation_config.json':'e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6',
    'LICENSE':'832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e',
    'tokenizer_config.json':'5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583',
    'tokenizer.json':'c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539',
    'model.safetensors':'dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee'
}
root=DATA/'qwen'
def download(url,path,*opts):
    subprocess.run(['curl.exe','--proto','=https','--proto-redir','=https','-fLsS','--retry','5',
        '--connect-timeout','25','--max-time','600',*opts,'-o',str(path),url],check=True)
def fetch():
    root.mkdir(exist_ok=True,parents=True)
    for name,expected in checks.items():
        dst=root/name
        if dst.exists():
            if sha(dst)!=expected:raise ValueError('Unexpected existing file: '+name)
            print('Verified',name)
            continue
        tmp=root/(name+'.partial')
        chunks=[]
        if name=='model.safetensors':
            total=3087467144;size=8*1024*1024
            def get(i):
                start=size*i;end=min(total,start+size)-1
                f=root/('download-%04d.chunk'%i)
                if not f.exists() or f.stat().st_size!=end-start+1:
                    download(source+name+'?download=true&chunk='+str(i),f,'-r',f'{start}-{end}')
                if f.stat().st_size!=end-start+1:raise ValueError('Incomplete model chunk')
                return f
            with ThreadPoolExecutor(6) as pool:
                chunks=list(pool.map(get,range((total+size-1)//size)))
            with tmp.open('wb') as out:
                for f in chunks:out.write(f.read_bytes())
        else:download(source+name,tmp)
        if sha(tmp)!=expected:raise ValueError('Unexpected file contents: '+name)
        tmp.rename(dst)
        for f in chunks:f.unlink()
        print('Installed',name)
if __name__=='__main__':fetch()