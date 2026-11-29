"""Air-gapped inference process. The only accepted model is the pinned safetensors file."""
import os,sys,json,hashlib
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'local-data'
sys.path.insert(0,str(base/'llm-deps'))
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
folder=base/'qwen'
with (folder/'model.safetensors').open('rb') as f:
    if hashlib.file_digest(f,'sha256').hexdigest()!='dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee':raise ValueError('Unexpected weights')
device='cuda' if os.getenv('AERO_INFERENCE')!='cpu' and torch.cuda.is_available() else 'cpu'
if device=='cpu':torch.set_num_threads(2)
tok=AutoTokenizer.from_pretrained(folder,local_files_only=True,trust_remote_code=False)
model=AutoModelForCausalLM.from_pretrained(folder,torch_dtype=torch.float16 if device=='cuda' else torch.float32,
    use_safetensors=True,local_files_only=True,trust_remote_code=False).to(device).eval()
for line in sys.stdin:
    try:
        messages=json.loads(line)
        prompt=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        ids=tok([prompt],return_tensors='pt').to(device)
        with torch.inference_mode():
            out=model.generate(**ids,max_new_tokens=140,do_sample=False,top_p=1.,temperature=1.,top_k=50,pad_token_id=tok.eos_token_id)
        print(json.dumps({'text':tok.decode(out[0][ids.input_ids.shape[-1]:],skip_special_tokens=True),'device':device}),flush=True)
    except Exception as e:print(json.dumps({'error':str(e)[:220]}),flush=True)
