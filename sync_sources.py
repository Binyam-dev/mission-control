from pathlib import Path
import sqlite3,subprocess,json,datetime,re
ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
REPOS={'Errio':'Binyam-dev/FetchMe','AdenEats':'Binyam-dev/aden-eats','AdenClean':'Binyam-dev/adenclean'}
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def fetch(repo):
 cmd=['gh','api','repos/'+repo+'/pulls?state=open&per_page=100','--jq','[.[] | {number,title,updated_at,html_url,head_sha:.head.sha}]']
 result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=35)
 if result.returncode:raise RuntimeError((result.stderr or 'GitHub unavailable')[:180])
 return json.loads(result.stdout)
def run():
 with sqlite3.connect(DB,timeout=30) as c:
  c.row_factory=sqlite3.Row
  c.execute('CREATE TABLE IF NOT EXISTS source_snapshots(project_id INTEGER PRIMARY KEY, source TEXT NOT NULL, payload TEXT NOT NULL, checked TEXT NOT NULL, error TEXT)')
  for name,repo in REPOS.items():
   p=c.execute('SELECT id,repo FROM projects WHERE name=?',(name,)).fetchone()
   if not p:continue
   try:
    prs=fetch(repo)
    old=c.execute('SELECT payload FROM source_snapshots WHERE project_id=?',(p['id'],)).fetchone()
    previous=json.loads(old['payload']) if old else None
    old_map={x['number']:(x['head_sha'],x['title']) for x in previous} if previous is not None else {}
    new_map={x['number']:(x['head_sha'],x['title']) for x in prs}
    changes=[]
    if previous is not None:
     for n in sorted(new_map.keys()-old_map.keys()):changes.append(f'PR #{n} opened: {next(x["title"] for x in prs if x["number"]==n)}')
     for n in sorted(old_map.keys()-new_map.keys()):changes.append(f'PR #{n} no longer open (merged/closed unverified)')
     for n in sorted(old_map.keys()&new_map.keys()):
      if old_map[n]!=new_map[n]:changes.append(f'PR #{n} head/title changed')
    c.execute('INSERT INTO source_snapshots(project_id,source,payload,checked,error) VALUES(?,?,?,?,NULL) ON CONFLICT(project_id) DO UPDATE SET payload=excluded.payload,checked=excluded.checked,error=NULL',(p['id'],'GitHub',json.dumps(prs),utc()))
    if not p['repo']:c.execute('UPDATE projects SET repo=? WHERE id=?',(repo,p['id']))
    for change in changes:
     url='https://github.com/'+repo+'/pulls'
     c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(p['id'],'GitHub read-only',change,url,utc()))
    print(name, 'PRs',len(prs),'changes',len(changes))
   except Exception as exc:
    print(name,'SYNC ERROR',str(exc)[:180])
    c.execute('INSERT INTO source_snapshots(project_id,source,payload,checked,error) VALUES(?,?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET checked=excluded.checked,error=excluded.error',(p['id'],'GitHub','[]',utc(),str(exc)[:180]))
  c.commit()
if __name__=='__main__':run()
