"""One-shot, JSON-only Codex inference. No MCP credentials or project directory in the subprocess."""
import json, os, shutil, subprocess, tempfile, threading, time, re
from pathlib import Path

CHOICE={'type':'object','additionalProperties':False,'properties':{
    'tool':{'type':'string'},'arguments':{'type':'string'},'answer':{'type':'string'}},
    'required':['tool','arguments','answer']}
FLAGS=['exec','--ignore-user-config','--ephemeral','--skip-git-repo-check','--sandbox','read-only',
       '--no-subagents','--no-read-memories','--web-search','disabled','--disable','shell_tool',
       '--disable','plugins','--disable','hooks','--disable','apps','--color','never']
CREATE=getattr(subprocess,'CREATE_NO_WINDOW',0)
CACHE={}
LOCK=threading.Lock()
SLOTS=threading.BoundedSemaphore(2)

def executable():
    target=os.getenv('AERO_CODEX_CLI')
    if target:
        f=Path(target)
        return str(f) if f.is_absolute() and f.is_file() and (os.name!='nt' or f.suffix.lower()=='.exe') else ''
    path=shutil.which('codex.exe' if os.name=='nt' else 'codex')
    if path:return path
    if os.name=='nt':
        # Desktop app's location can change when updating. Resolve by package, without touching auth files.
        ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        try:
            p=subprocess.run([str(ps),'-NoProfile','-NonInteractive','-Command',
                '(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation'],
                capture_output=True,text=True,creationflags=CREATE,timeout=6)
            if p.returncode==0 and p.stdout.strip():
                f=Path(p.stdout.strip())/'app/resources/codex.exe'
                if f.is_file():return str(f)
        except (OSError,subprocess.TimeoutExpired):pass
    return ''

def environment():
    keep={'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','TMPDIR','USERPROFILE','USER','USERNAME','HOMEDRIVE','HOMEPATH',
          'HOME','APPDATA','LOCALAPPDATA','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','PATHEXT','COMSPEC',
          'CODEX_HOME','LANG','LC_ALL','HTTP_PROXY','HTTPS_PROXY','NO_PROXY','ALL_PROXY','SSL_CERT_FILE'}
    return {k:v for k,v in os.environ.items() if k.upper() in keep}

def status(fresh=False):
    with LOCK:
        if not fresh and CACHE.get('expires',0)>time.monotonic():return dict(CACHE['public'])
        exe=executable()
        d=dict(ready=False,model=os.environ.get('AERO_CODEX_MODEL','').strip() or 'Codex 默认模型',message='找不到 Codex CLI，请安装后检查路径')
        if exe:
            try:
                with tempfile.TemporaryDirectory(prefix='xa-check-') as temp:
                    p=subprocess.run([exe,'login','status'],stdin=subprocess.DEVNULL,capture_output=True,env=environment(),
                        cwd=temp,timeout=8,creationflags=CREATE)
                if p.returncode==0:
                    d.update(ready=True,message='已登录 ChatGPT' if b'chatgpt' in (p.stdout+p.stderr).lower() else 'Codex CLI 已登录')
                else:d['message']='请在本机运行 codex login 登录后重新检测'
            except (OSError,subprocess.TimeoutExpired):d['message']='无法检测 Codex CLI，请检查安装和登录状态'
        CACHE.update(expires=time.monotonic()+60,public=d,exe=exe)
        return dict(d)

def infer(prompt):
    info=status()
    if not info['ready']:raise ValueError(info['message'])
    model=os.getenv('AERO_CODEX_MODEL','').strip()
    if model and not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}',model):raise ValueError('Codex 模型名称无效')
    if not SLOTS.acquire(timeout=3):raise ValueError('Codex 正在处理其他请求，请稍后再试')
    try:
        with tempfile.TemporaryDirectory(prefix='xa-model-') as temp:
            root=Path(temp)
            schema=root/'reply.schema.json';out=root/'answer.json'
            schema.write_text(json.dumps(CHOICE),encoding='utf8')
            cmd=[CACHE['exe'],*FLAGS,*(['--model',model] if model else []),'--output-schema',str(schema),
                 '--output-last-message',str(out),'-']
            try:
                p=subprocess.run(cmd,input=prompt.encode('utf8'),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                    cwd=root,env=environment(),timeout=90,creationflags=CREATE)
            except subprocess.TimeoutExpired:raise ValueError('Codex 响应超过 90 秒，请稍后重试') from None
            except OSError:raise ValueError('无法启动 Codex CLI，请重新检测安装状态') from None
            if p.returncode or not out.is_file():
                err=p.stderr.lower()
                if b'401' in err or b'not logged' in err:raise ValueError('Codex 登录已失效，请重新登录')
                if b'429' in err or b'usage limit' in err:raise ValueError('Codex 额度或频率受限，请稍后再试')
                if b'unexpected argument' in err or b'unknown feature' in err:raise ValueError('Codex CLI 版本不兼容，请更新后重试')
                if b'not supported' in err:raise ValueError('当前账号或 CLI 不支持所选模型或输出格式')
                raise ValueError('Codex 调用失败，请检查网络、模型和登录状态')
            try:
                data=json.loads(out.read_text('utf8'))
                if not isinstance(data,dict) or set(data)!=set(CHOICE['required']) or not all(isinstance(v,str) for v in data.values()):raise ValueError()
                if len(data['answer'])>8000 or len(data['arguments'])>10000:raise ValueError()
                return data
            except (OSError,ValueError):raise ValueError('Codex 返回格式异常，已停止本次调用') from None
    finally:SLOTS.release()
