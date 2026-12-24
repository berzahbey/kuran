"""Ücretsiz modelleri aynı ayette (10:7) sınar; uygulamaya hiçbir şey kaydetmez. gorus.sh dene ile çalışır."""
import json,os,re,time,threading,urllib.request,urllib.error
NV=os.environ["NVIDIA_KEY"];U=os.environ.get("UYG","http://127.0.0.1:8120");N=os.environ.get("NVU","https://integrate.api.nvidia.com/v1")
r=urllib.request.Request(U+"/api/ayet/10/7/kaynak",headers={"X-Isci":open("/veri/.isci-anahtar").read().strip()})
p=json.loads(urllib.request.urlopen(r,timeout=300).read());kilit=threading.Lock()
print("Kaynak:",len(p["mesaj"]),"harf. En fazla 10 dakika surer...",flush=True)
def gemini(m):
    r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/"+m+":generateContent",json.dumps({"systemInstruction":{"parts":[{"text":p["sistem"]}]},"contents":[{"role":"user","parts":[{"text":p["mesaj"]}]}],"generationConfig":{"temperature":0.2,"responseMimeType":"application/json"}}).encode(),{"Content-Type":"application/json","x-goog-api-key":os.environ.get("GEMINI_KEY","")})
    return "".join(x.get("text","") for x in json.loads(urllib.request.urlopen(r,timeout=500).read())["candidates"][0]["content"]["parts"])
def dene(m):
    b=time.time();t="";ilk=None;son=""
    try:
        if m.startswith("gemini"): t=gemini(m)
        else:
         q=urllib.request.Request(N+"/chat/completions",json.dumps({"model":m,"temperature":0.2,"max_tokens":16000,"stream":True,"messages":[{"role":"system","content":p["sistem"]},{"role":"user","content":p["mesaj"]}]}).encode(),{"Content-Type":"application/json","Accept":"text/event-stream","Authorization":"Bearer "+NV})
         with urllib.request.urlopen(q,timeout=300) as y:
            for s in y:
                s=s.decode("utf-8","ignore").strip()
                if time.time()-b>570: son="sure doldu";break
                if not s.startswith("data:") or "[DONE]" in s: continue
                c=json.loads(s[5:]).get("choices") or []
                if ilk is None: ilk=time.time()-b
                if c: t+=(c[0].get("delta") or {}).get("content") or ""
        j=re.search(r"\{.*\}",re.sub(r"<think>.*?</think>","",t,flags=re.S),re.S)
        d=json.loads(j.group(0)) if j else None
        son=son or ("TAMAM" if d else "JSON yok")
    except urllib.error.HTTPError as e: d=None;son=f"{e.code} "+e.read().decode("utf-8","ignore")[:120]
    except Exception as e: d=None;son=repr(e)[:150]
    with kilit:
        print(f"\n=== {m}: {son} | ilk cevap {ilk or 0:.0f} sn, toplam {time.time()-b:.0f} sn",flush=True)
        if d: print(json.dumps(d,ensure_ascii=False)[:1800],flush=True)
M=["gemini-flash-latest","moonshotai/kimi-k3.1-pro","nvidia/nemotron-3-ultra-550b-a55b","z-ai/glm-5.3-flash","minimaxai/minimax-m3.1-flash","stepfun-ai/step-5-preview","thinkingmachines/inkling-2-small","qwen/qwen4-35b-a3b","nvidia/nemotron-3.5-super-vl-120b-a12b"]
T=[threading.Thread(target=dene,args=(m,),daemon=True) for m in M]
[t.start() for t in T];[t.join(max(1,600-i)) for i,t in enumerate(T)]
print("\nBITTI",flush=True);os._exit(0)
