import sqlite3
from counter import totals
from job_queue import JobQueue, QueueFull
from pulse_job import api, generate
from publish import SyncWorker
import ctypes as c, csv, io, json, shutil, subprocess, time, threading, webbrowser, secrets
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from collections import deque
home=Path(__file__).parent
history=deque(maxlen=720)
lock=threading.Lock()
sync=SyncWorker()
bench={}
kernel=c.WinDLL("kernel32")
kernel.GetTickCount64.restype=c.c_ulonglong
def cpu():
    vals=[c.c_ulonglong() for i in range(3)]
    if not kernel.GetSystemTimes(*(c.byref(v) for v in vals)): return (0,0)
    i,k,u=[v.value for v in vals]
    return i,k+u
prev=cpu()
def sample():
    global prev
    idle,total=cpu()
    dt=total-prev[1]
    m=(c.c_ulonglong*8)()
    m[0]=64
    d=dict(t=int(time.time()),cpu=round(100*(1-(idle-prev[0])/dt),1) if dt else None,uptime=kernel.GetTickCount64()//60000)
    prev=idle,total
    if kernel.GlobalMemoryStatusEx(c.byref(m)):
        d.update(ram=round((m[1]-m[2])/2**30,2),capacity=round(m[1]/2**30,2))
    for drive in 'CD':
        try:
            cap,used,free=shutil.disk_usage(drive+':/')
            d[drive]=[round(free/2**30,1),round(cap/2**30,1)]
        except OSError:pass
    try:
        output=subprocess.check_output(['nvidia-smi','-i','0','--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,pstate,power.draw','--format=csv,noheader,nounits'],text=True,timeout=4,creationflags=0x08000000,stderr=subprocess.DEVNULL)
        name,temp,gpu,used,cap,state,power=next(csv.reader(output.splitlines(),skipinitialspace=True))
        d.update(name=name,state=state)
        for field,val in zip(['temp','gpu','used','cap','watts'],[temp,gpu,used,cap,power]):
            try:d[field]=float(val)
            except ValueError:pass
    except Exception:pass
    try:
        models=api('ps')['models']
        d['models']=[dict(name=x['name'],size=round(x['size']/2**30,2),pct=round(100*x['size_vram']/max(1,x['size'])),context=x.get('context_length')) for x in models]
    except Exception:pass
    return d
def collect():
    while True:
        start=time.monotonic()
        reading=sample()
        with lock:
            try:
                counts["lifetime"],counts["lifetime_jobs"]=totals()
            except (OSError, sqlite3.Error):
                pass  # Keep collecting hardware readings while SQLite is busy.
            account(reading)
            history.append(reading)
        time.sleep(max(1,5-time.monotonic()+start))
def test():
    global bench
    try:
        x=api('generate',dict(model='qwen2.5:3b',prompt='Explain how a database index works in simple language.',stream=False,options=dict(num_predict=120,temperature=0)))
        bench=dict(state='Complete',tokens=x['eval_count'],rate=round(x['eval_count']*1e9/x['eval_duration'],2),seconds=round(x['total_duration']/1e9,2),prompt=x.get('prompt_eval_count'),load=round(x.get('load_duration',0)/1e6),at=time.strftime('%H:%M:%S'))
    except Exception:bench=dict(state='Failed. Check Ollama and qwen2.5:3b.')

code=secrets.token_hex(10)
session=''
expires=0
initial=totals()
counts=dict(lifetime=initial.tokens,lifetime_jobs=initial.jobs,requests=0,input_tokens=0,output_tokens=0,saved_est=0)
idle_w,load_w=25.,90.
energy=gpu_energy=seconds=gpu_seconds=0.
def account(d):
    global energy,gpu_energy,seconds,gpu_seconds
    load=max(d.get('gpu') or 0,d.get('cpu') or 0)
    d['system_w_est']=round(idle_w+(load_w-idle_w)*min(1,max(0,load/100)),2) if d.get('gpu') is not None and d.get('cpu') is not None else None
    if history:
        p=history[-1]
        dt=d['t']-p['t']
        if 0<dt<=12:
            for k in ('system_w_est','watts'):
                if d.get(k) is None or p.get(k) is None:continue
                wh=(d[k]+p[k])*dt/7200
                if k=='watts':gpu_energy+=wh;gpu_seconds+=dt
                else:energy+=wh;seconds+=dt
    d.update(counts,system_wh_est=round(energy,4) if seconds else None,gpu_wh=round(gpu_energy,4) if gpu_seconds else None,covered_s=seconds,gpu_s=gpu_seconds,idle_w=idle_w,load_w=load_w)
def task(prompt):
    x=generate(prompt)
    sync.wake.set()
    a,b=x['prompt_eval_count'],x['eval_count']
    with lock:
        counts['lifetime'],counts['lifetime_jobs']=totals()
        counts['requests']+=1
        counts['input_tokens']+=a
        counts['output_tokens']+=b
        counts['saved_est']+=a+b
    return dict(answer=x['response'],tokens=a+b)
jobs=JobQueue(task)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,kind='application/json',status=200):
        self.send_response(status)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data.encode())
    def valid(self):
        return self.headers.get('Host')==host and self.headers.get('Origin','http://'+host)=='http://'+host
    def auth(self):
        return self.valid() and bool(session) and time.monotonic()<expires and secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+session).encode())
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        if self.path=='/':return self.send((home/'index.html').read_text(encoding='utf8'),'text/html')
        if not self.auth():return self.send_error(401)
        with lock:
            rows=list(history)
            visible=dict(counts, github=sync.message)
        if self.path=='/data':return self.send(json.dumps([rows,bench,visible,jobs.status()]))
        if self.path.startswith('/jobs/'):
            value=self.path[6:]
            if not value.isascii() or not value.isdigit() or len(value)>15:return self.send_error(400)
            answer=jobs.answer(int(value))
            if answer is None:return self.send_error(404)
            return self.send(json.dumps(answer))
        if self.path=='/samples.csv':
            f=io.StringIO()
            w=csv.DictWriter(f,fieldnames='t cpu ram capacity temp gpu used cap watts uptime requests input_tokens output_tokens saved_est lifetime_jobs lifetime system_w_est system_wh_est covered_s gpu_wh gpu_s idle_w load_w'.split(),extrasaction='ignore')
            w.writeheader()
            w.writerows(rows)
            return self.send(f.getvalue(),'text/csv')
        self.send_error(404)
    def do_POST(self):
        global session,expires,bench,idle_w,load_w
        if not self.valid() or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=32000:raise ValueError()
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):raise ValueError()
        except Exception:return self.send_error(400)
        if self.path=='/login':
            if not secrets.compare_digest(digest(str(data.get('code',''))),code):return self.send_error(401)
            with lock:
                session=secrets.token_hex(32)
                expires=time.monotonic()+900
                return self.send(json.dumps(session))
        if not self.auth():return self.send_error(401)
        if self.path=='/logout':session='';expires=0
        elif self.path=='/settings':
            try:
                a,b=float(data['idle']),float(data['load'])
                if not 0<a<=b<=1000:raise ValueError()
            except Exception:return self.send_error(400)
            with lock:idle_w,load_w=a,b
        elif self.path in ('/jobs','/ask'):
            try:job=jobs.submit(data.get('prompt'))
            except ValueError:return self.send_error(400)
            except QueueFull:return self.send_error(429)
            if self.path=='/jobs':return self.send(json.dumps({'id':job.id}),status=202)
            # Preserve the original synchronous endpoint for existing clients.
            result=job.future.result()
            if not self.auth():return self.send_error(401)
            if result is None:return self.send_error(502)
            return self.send(json.dumps(result))
        elif self.path=='/pause':
            if type(data.get('paused')) is not bool:return self.send_error(400)
            jobs.set_paused(data['paused'])
        elif self.path=='/cancel':
            if type(data.get('id')) is not int or not jobs.cancel(data['id']):return self.send_error(409)
        elif self.path=='/clear':
            jobs.clear()
        elif self.path=='/test':
            if not jobs.benchmark(test):return self.send_error(409)
        else:return self.send_error(404)
        self.send('{}')
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    host='127.0.0.1:'+str(server.server_port)

    threading.Thread(target=collect,daemon=True).start()
    import getpass,hashlib
    salt=secrets.token_bytes(16)
    def digest(value):
        return hashlib.pbkdf2_hmac('sha256',value.encode(),salt,600000)
    while True:
        phrase=getpass.getpass('Set a private passphrase for this run (12+ characters): ')
        if len(phrase.strip())>=12 and phrase==getpass.getpass('Repeat passphrase: '):break
        print('Too short or mismatch. Try again.')
    code=digest(phrase)
    del phrase
    jobs.start()
    threading.Thread(target=sync.run, daemon=True).start()

    print("Open http://"+host+"   |   Ctrl+C to stop")
    webbrowser.open('http://'+host)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        jobs.close()
        server.server_close()





