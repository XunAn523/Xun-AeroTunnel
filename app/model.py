"""Model proposes an intent. Only the deterministic tool policy can commit it."""
from app.store import *
import httpx
from queue import Queue
import atexit
SYSTEM="""你是保时捷 Cayman 风洞的意图解析器。只输出一行 JSON，禁止估计载荷或生成脚本。格式 {"intent":"add","parts":["rear_wing"]}。intent 选择 add、update、remove、preview、compare、station、status、unknown。parts 是数组，可用 rear_wing 尾翼、front_canard 前保险杠两侧风刃、rear_diffuser 后部扩散器。尺寸和工况由程序读取，禁止提取、猜测或转换数值。"""
lock=threading.Lock()
process=None
route=None
last_use=0
def suspend():
    with lock:
        if time.monotonic()-last_use>600:stop()
def stop():
    global process
    if process and process.poll() is None:process.terminate()
    process=None
atexit.register(stop)
def local(messages):
    global process,last_use,route
    with lock:
        last_use=time.monotonic()
        device='cuda'
        if PG:
            from app.schedule import monitor
            device=monitor()['schedule']['inference']
        if process and route!=device:stop()
        route=device
        if not process or process.poll() is not None:
            with (DATA/'model-runtime.log').open('ab') as log:
                process=subprocess.Popen([PY,'-u','-m','app.local_llm'],cwd=ROOT,env={**env(),'AERO_INFERENCE':device},text=True,
                     encoding='utf8',stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,creationflags=0x8000000)
        process.stdin.write(pack(messages)+'\n');process.stdin.flush()
        out=Queue();p=process
        threading.Thread(target=lambda:out.put(p.stdout.readline()),daemon=True).start()
        try:reply=json.loads(out.get(timeout=50))
        except Exception:
            stop()
            raise ValueError('本地模型暂不可用')
        return reply['text'],'Qwen2.5-1.5B · '+reply['device']
def available():
    if os.environ.get('AERO_MODEL')=='off':return 'rules'

    if (DATA/'qwen/model.safetensors').exists() and os.environ.get('AERO_MODEL')!='off':return 'Qwen2.5-1.5B-Instruct'
    return 'rules'
def proposal(text):
    if not 1<=len(text.strip())<=1500:raise ValueError('输入为空或过长')
    messages=[dict(role='system',content=SYSTEM),dict(role='user',content=text)]
    try:
        if available()!='rules':raw,engine=local(messages)
        else:return {},'本地规则'
        value=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if isinstance(value,dict) and isinstance(value.get('parts'),list) and all(k in TEMPLATES for k in value['parts']):
            if value.get('intent') in ('add','preview','update','remove','compare','status','station','unknown'):
                return {'intent':value['intent'],'parts':list(dict.fromkeys(value['parts']))},engine
    except Exception:pass
    return {},'模型不可用 · 本地规则'
