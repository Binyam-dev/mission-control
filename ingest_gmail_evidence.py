from pathlib import Path
import sqlite3,json,datetime,sys,re
ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
ALLOWED={'Remote Job Applications','Aden Community Ventures LLC'}
def ingest(items):
 if not isinstance(items,list) or len(items)>100:raise ValueError('Expected <=100 evidence records')
 count=0
 with sqlite3.connect(DB,timeout=15) as c:
  c.row_factory=sqlite3.Row
  for item in items:
   if not isinstance(item,dict):continue
   project=item.get('project','')
   title=str(item.get('title',''))[:250]
   url=str(item.get('source_url',''))
   observed=str(item.get('observed',''))[:40]
   caveat=str(item.get('caveat','Unverified source report'))[:400]
   if project not in ALLOWED or not title or not url.startswith('https://mail.google.com/') or not observed:continue
   p=c.execute('SELECT id FROM projects WHERE name=?',(project,)).fetchone()
   if not p:continue
   cur=c.execute('INSERT OR IGNORE INTO external_evidence(project_id,title,observed,source_url,caveat,imported) VALUES(?,?,?,?,?,?)',(p['id'],title,observed,url,caveat,datetime.datetime.now(datetime.timezone.utc).isoformat()))
   if cur.rowcount:
    c.execute('INSERT INTO events(project_id,kind,detail,evidence,observed) VALUES(?,?,?,?,?)',(p['id'],'Gmail source-reported',title,url,datetime.datetime.now(datetime.timezone.utc).isoformat()))
    count+=1
  c.commit()
 return count
if __name__=='__main__':
 path=Path(sys.argv[1]).resolve()
 if path.parent!=ROOT or path.suffix.lower()!='.json':raise SystemExit('JSON input must be within MissionControl directory')
 print(json.dumps({'imported_new':ingest(json.loads(path.read_text(encoding='utf-8')))}))
