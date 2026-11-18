from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, sqlite3, datetime, subprocess, urllib.parse, secrets, os

ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
TOKEN=secrets.token_urlsafe(32)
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
  return self.headers.get('X-Mission-Token')==TOKEN and self.headers.get('Host','') in ('127.0.0.1:18766','localhost:18766','msi.tail97c0ac.ts.net:8443') and self.headers.get('Origin','') in ('','http://127.0.0.1:18766','http://localhost:18766','https://msi.tail97c0ac.ts.net:8443')
 def do_GET(self):
  if urllib.parse.urlsplit(self.path).path=='/':
   b=(ROOT/'index.html').read_text(encoding='utf-8').replace('{{TOKEN}}',TOKEN).encode('utf-8');self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
  if not self.auth():return self.send(403,{'error':'Forbidden'})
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
   if length>20000: return self.send(413,{'error':'Too large'})
   data=json.loads(self.rfile.read(length) or b'{}')
   c=db()
   if self.path=='/api/projects':
    name=data.get('name','')
    repo=data.get('repo','')
    if not isinstance(name,str) or not 1 <= len(name.strip()) <= 100:
     return self.send(400,{'error':'Enter a project name of 1 to 100 characters'})
    import re
    if not isinstance(repo,str) or (repo and not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+',repo)):
     return self.send(400,{'error':'Use owner/repository or leave the repository blank'})
    name=name.strip()
    with c:
     c.execute('BEGIN IMMEDIATE')
     if c.execute('SELECT 1 FROM projects WHERE name=? COLLATE NOCASE',(name,)).fetchone():
      return self.send(409,{'error':'Project already registered'})
     stamp=now()
     pid=c.execute("INSERT INTO projects(name,repo,status,next_action,owner,due,blocker,evidence,verified_at,updated) VALUES(?,?,'Unverified','Verify project scope and release destination','AI','','','','',?)",(name,repo,stamp)).lastrowid
     c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(pid,'project registered',name,'',stamp))
    self.send(201,{'id':pid})
   elif self.path=='/api/update':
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
    c.commit();self.send(200,{'ok':True})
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
if __name__=='__main__':
 db().close()
 print('Mission Control: http://127.0.0.1:18766',flush=True)
 ThreadingHTTPServer(('127.0.0.1',18766),Handler).serve_forever()
