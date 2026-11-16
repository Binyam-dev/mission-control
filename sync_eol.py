from pathlib import Path
import sqlite3,datetime,json,hashlib
ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
EOL=Path('D:/EOL Folder')
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def run():
 with sqlite3.connect(DB,timeout=30) as c:
  c.row_factory=sqlite3.Row
  c.execute('CREATE TABLE IF NOT EXISTS eol_inventory(path TEXT PRIMARY KEY, filename TEXT, extension TEXT, bytes INTEGER, modified TEXT, observed TEXT)')
  c.execute('CREATE TABLE IF NOT EXISTS integration_checks(name TEXT PRIMARY KEY,status TEXT,detail TEXT,checked TEXT)')
  if not EOL.is_dir():
   c.execute('INSERT INTO integration_checks VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET status=excluded.status,detail=excluded.detail,checked=excluded.checked',('EOL','unavailable','D:/EOL Folder not accessible',utc()))
   c.commit();print('EOL unavailable');return
  files=[]
  for p in EOL.rglob('*'):
   try:
    if p.is_file() and p.suffix.lower() in {'.rvt','.rfa','.pdf','.xlsx','.xlsm','.docx','.csv','.json','.txt'}:
     st=p.stat();files.append((str(p.relative_to(EOL)),p.name,p.suffix.lower(),st.st_size,datetime.datetime.fromtimestamp(st.st_mtime,datetime.timezone.utc).isoformat(),utc()))
   except (PermissionError,OSError):continue
  old={x['path']:(x['bytes'],x['modified']) for x in c.execute('SELECT path,bytes,modified FROM eol_inventory')}
  current={x[0]:(x[3],x[4]) for x in files}
  changes=[f'{path}: {"new" if path not in old else "modified"}' for path,v in current.items() if old.get(path)!=v]
  changes += [f'{path}: no longer present' for path in old if path not in current]
  c.execute('DELETE FROM eol_inventory')
  c.executemany('INSERT INTO eol_inventory VALUES(?,?,?,?,?,?)',files)
  c.execute('INSERT INTO integration_checks VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET status=excluded.status,detail=excluded.detail,checked=excluded.checked',('EOL','source-reported',f'{len(files)} engineering files inventoried; native Revit verification not performed',utc()))
  project=c.execute("SELECT id FROM projects WHERE name='EOL Engineering'").fetchone()
  if project and old:
   for change in changes[:100]:
    c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(project['id'],'EOL inventory',change,'',utc()))
  c.commit()
  print(json.dumps({'files':len(files),'changes':len(changes),'native_model_verified':False}))
if __name__=='__main__':run()
