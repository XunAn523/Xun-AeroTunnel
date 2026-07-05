from concurrent.futures import ThreadPoolExecutor
import subprocess, time, hashlib, pathlib, math
rev="4de13258303883538bd53b696b452bf8099f0858"
def fetch(filename,size,sha):
 root=pathlib.Path("local-data/v2/encoder")
 root.mkdir(parents=True,exist_ok=True)
 target=root/pathlib.Path(filename).name
 if target.exists() and hashlib.file_digest(target.open("rb"),"sha256").hexdigest()==sha:return
 chunk=8*1024*1024
 def part(i):
  start=chunk*i;stop=min(size,(i+1)*chunk)-1
  dest=root/f"{target.name}.part{i:04d}"
  if dest.exists() and dest.stat().st_size==stop-start+1:return dest
  for t in range(4):
     url="https://huggingface.co/Xenova/bge-m3/resolve/"+rev+"/"+filename+"?download=true&chunk="+str(i)
     a=subprocess.run(["curl.exe","-sSfL","--connect-timeout","18","--max-time","280","-r",f"{start}-{stop}","-o",str(dest),url],stderr=subprocess.PIPE)
     if not a.returncode and dest.stat().st_size==stop-start+1:return dest
     time.sleep(2+t)
  raise ValueError([i,a.returncode,a.stderr[:100]])
 with ThreadPoolExecutor(12) as t:
  d=part(0)
  for j,p in enumerate(t.map(part,range(math.ceil(size/chunk)))):
     if j%20==0: print(j,flush=True)
 with open(root/"model.combined","wb") as w:
  for j in range(math.ceil(size/chunk)): w.write(part(j).read_bytes())
 with open(root/"model.combined","rb") as f:
  assert hashlib.file_digest(f,'sha256').hexdigest()==sha
 (root/"model.combined").replace(target)
 for j in range(math.ceil(size/chunk)): (root/f"{target.name}.part{j:04d}").unlink()
if __name__=="__main__":
 fetch("onnx/model_quantized.onnx",569694530,"0826f8c1ab9edf1801db86c61919d4d108e8bfc0b809ec823ad366882ff0b77d")
 fetch("tokenizer.json",17082821,"6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790")