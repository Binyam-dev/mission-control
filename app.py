from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from contextlib import closing
from src.council import Council, CouncilError
import json, sqlite3, datetime, subprocess, urllib.parse, secrets, os

ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
TOKEN=secrets.token_urlsafe(32)
TAILNET='msi.tail97c0ac.ts.net:8443'
PROJECTS=[
('Errio','Binyam-dev/FetchMe','Review release PRs and validate branch','AI','PR #104 notes deployed secret-lookup issue'),
('AdenEats','','Complete staging Android notification QA','AI','Real-device acceptance unverified'),
('AdenClean','','Verify PR #1 and deployment status','AI','Current CI/deployment evidence missing'),
('EOL Engineering','','Verify Template V5.1 markups against native Revit model','Me','Native model signoff outstanding'),
('Remote Job Applications','','Prepare remote-only US roles >= $80k','AI','Application shortlist not verified'),
('Aden Community Ventures LLC','','Verify Maryland approval and EIN before Mercury onboarding','Me','Formation approval and EIN unverified')]
def db():
 c=sqlite3.connect(DB);c.row_factory=sqlite3.Row
 c.execute('CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, name TEXT UNIQUE, repo TEXT, status TEXT, next_action TEXT, owner TEXT, due TEXT, blocker TEXT, evidence TEXT, verified_at TEXT, focus INTEGER DEFAULT 0, updated TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, project_id INTEGER, kind TEXT, detail TEXT, evidence TEXT, observed TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS briefings (id INTEGER PRIMARY KEY, created TEXT, event_id INTEGER)')
 if not c.execute('SELECT count(*) FROM projects').fetchone()[0]:
  for name,repo,action,owner,blocker in PROJECTS:
   c.execute('INSERT INTO projects(name,repo,status,next_action,owner,due,blocker,evidence,verified_at,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(name,repo,'Unverified',action,owner,'',blocker,'','',''))
  c.commit()
 return c
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,format,*args):
  return
 def send(self,code,data):
  b=json.dumps(data).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def auth(self):
  port=self.server.server_port
  hosts=(f'127.0.0.1:{port}',f'localhost:{port}')
  tailnet=(TAILNET,) if port==18766 else ()
  origins=('',*('http://'+host for host in hosts),*('https://'+host for host in tailnet))
  return (secrets.compare_digest(self.headers.get('X-Mission-Token','').encode(),TOKEN.encode())
          and self.headers.get('Host','') in hosts+tailnet and self.headers.get('Origin','') in origins)
 def council_get(self,path):
  try:
   with closing(db()) as c:
    if path=='/api/council':
     return self.send(200,self.server.council.list_runs(c))
    run_id=path.removeprefix('/api/council/')
    if not run_id.isascii() or not run_id.isdigit() or len(run_id)>10:
     raise CouncilError(404,'Unknown Council run.')
    return self.send(200,self.server.council.details(c,int(run_id)))
  except CouncilError as e:
   return self.send(e.status,{'error':str(e)})
 def do_GET(self):
  if urllib.parse.urlsplit(self.path).path=='/':
   b=(ROOT/'index.html').read_text(encoding='utf-8').replace('{{TOKEN}}',TOKEN).encode('utf-8');self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
  if not self.auth():return self.send(403,{'error':'Forbidden'})
  if self.path=='/api/council' or self.path.startswith('/api/council/'):
   return self.council_get(self.path)
  c=db()
  if self.path=='/api/daily-latest':
   if not c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_briefings'").fetchone():self.send(200,{'text':'No daily briefing generated yet.'})
   else:
    latest=c.execute('SELECT report_file,created FROM daily_briefings ORDER BY id DESC LIMIT 1').fetchone()
    if not latest:self.send(200,{'text':'No daily briefing generated yet.'})
    else:
     path=Path(latest['report_file']).resolve()
     if path.parent!=(ROOT/'briefings').resolve():self.send(403,{'error':'Invalid report path'})
     else:self.send(200,{'text':path.read_text(encoding='utf-8')[:40000],'created':latest['created']})
  elif self.path=='/api/state':
   self.send(200,{'projects':[dict(x) for x in c.execute('SELECT * FROM projects ORDER BY id')],'events':[dict(x) for x in c.execute('SELECT * FROM events ORDER BY id DESC LIMIT 100')],'briefings':[dict(x) for x in c.execute('SELECT * FROM briefings ORDER BY id DESC LIMIT 20')],'external_evidence':[dict(x) for x in c.execute('SELECT project_id,title,observed,source_url,caveat FROM external_evidence ORDER BY observed DESC')] if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='external_evidence'").fetchone() else [],'integration_checks':[dict(x) for x in c.execute('SELECT name,status,detail,checked FROM integration_checks')] if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='integration_checks'").fetchone() else [],'sources':[dict(x) for x in c.execute('SELECT project_id,source,checked,error FROM source_snapshots ORDER BY project_id')] if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='source_snapshots'").fetchone() else [],'daily_briefings':[dict(x) for x in c.execute('SELECT id,created,report_file FROM daily_briefings ORDER BY id DESC LIMIT 20')] if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_briefings'").fetchone() else []})
  else:self.send(404,{'error':'Not found'})
  c.close()
 def do_POST(self):
  if not self.auth():return self.send(403,{'error':'Forbidden'})
  try:
   length=int(self.headers.get('Content-Length','0'))
   if not 0<=length<=20000: return self.send(413,{'error':'Invalid body size'})
   try:
    data=json.loads(self.rfile.read(length) or b'{}')
   except (ValueError,UnicodeError):
    return self.send(400,{'error':'Invalid JSON'})
   if not isinstance(data,dict):
    return self.send(400,{'error':'Expected a JSON object'})
   if self.path.startswith('/api/council/'):
    try:
     with closing(db()) as c:
      return self.send(200,self.server.council.action(
       c,self.path.removeprefix('/api/council/'),data,self.headers.get('X-Council-Key')))
    except CouncilError as e:
     return self.send(e.status,{'error':str(e)})
   c=db()
   if self.path=='/api/update':
    pid=int(data['id']);allowed=('status','next_action','owner','due','blocker','evidence','repo','focus')
    old=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
    if not old:return self.send(404,{'error':'Unknown project'})
    patch={k:data[k] for k in allowed if k in data}
    if 'focus' in patch and patch['focus'] and not old['focus'] and c.execute('SELECT count(*) FROM projects WHERE focus=1').fetchone()[0]>=2:return self.send(409,{'error':'Two active focus projects maximum'})
    if patch.get('status')=='Verified complete' and not (patch.get('evidence') or old['evidence']).startswith('https://'):return self.send(400,{'error':'Evidence URL required'})
    if not patch:return self.send(400,{'error':'No changes'})
    patch['updated']=now()
    c.execute('UPDATE projects SET '+','.join(k+'=?' for k in patch)+' WHERE id=?',list(patch.values())+[pid])
    c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(pid,'manual update',', '.join(patch.keys()),patch.get('evidence',''),now()))
    c.commit()
    self.server.council.wake.set()
    self.send(200,{'ok':True})
   elif self.path=='/api/sync':
    pid=int(data['id']);p=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
    if not p or not p['repo'] or '/' not in p['repo']:return self.send(400,{'error':'Configure a GitHub repository first'})
    repo=p['repo']
    if not all(s.replace('-','').replace('_','').replace('.','').isalnum() for s in repo.split('/')):return self.send(400,{'error':'Invalid repository'})
    result=subprocess.run(['gh','api','repos/'+repo+'/pulls?state=open&per_page=10','--jq','[.[] | {number,title}]'],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=25)
    if result.returncode:return self.send(502,{'error':'GitHub read failed; no status changed'})
    prs=json.loads(result.stdout);detail='Open PRs: '+(', '.join('#'+str(x['number'])+' '+x['title'][:60] for x in prs) or 'none')
    link='https://github.com/'+repo+'/pulls'
    c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(pid,'GitHub read-only',detail,link,now()))
    c.commit();self.send(200,{'ok':True,'detail':detail})
   elif self.path=='/api/briefing':
    prev=c.execute('SELECT event_id FROM briefings ORDER BY id DESC LIMIT 1').fetchone();last=prev['event_id'] if prev else 0
    events=[dict(x) for x in c.execute('SELECT * FROM events WHERE id>? ORDER BY id',(last,))]
    latest=c.execute('SELECT COALESCE(MAX(id),0) FROM events').fetchone()[0]
    c.execute('INSERT INTO briefings(created,event_id) VALUES(?,?)',(now(),latest));c.commit()
    self.send(200,{'changes':events,'attention':[dict(x) for x in c.execute("SELECT name,blocker,next_action FROM projects WHERE blocker<>''")],'note':'No verified changes' if not any(e['kind']=='GitHub read-only' for e in events) else 'Source-reported changes only; not independently validated'})
   else:self.send(404,{'error':'Not found'})
   c.close()
  except Exception as e:self.send(500,{'error':str(e)[:180]})
def create_server(port=18766, *, model=None):
 server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
 try:
  server.council=Council(db,ROOT,model=model)
  return server
 except Exception:
  server.server_close()
  raise

if __name__=='__main__':
 with create_server() as server:
  server.council.start()
  print('Mission Control: http://127.0.0.1:18766',flush=True)
  try:
   server.serve_forever()
  finally:
   server.council.stop.set()
   server.council.wake.set()





