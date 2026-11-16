from pathlib import Path
import sqlite3, json, datetime, hashlib, sys
ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
OUT=ROOT/'briefings'
OUT.mkdir(exist_ok=True)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def run():
 with sqlite3.connect(DB,timeout=15) as c:
  c.row_factory=sqlite3.Row
  c.execute('CREATE TABLE IF NOT EXISTS daily_briefings (id INTEGER PRIMARY KEY, created TEXT NOT NULL, snapshot TEXT NOT NULL, last_event_id INTEGER NOT NULL, report_file TEXT NOT NULL)')
  projects=[dict(x) for x in c.execute('SELECT * FROM projects ORDER BY id')]
  last=c.execute('SELECT snapshot,last_event_id FROM daily_briefings ORDER BY id DESC LIMIT 1').fetchone()
  previous={p['id']:p for p in json.loads(last['snapshot'])} if last else {}
  events=[dict(x) for x in c.execute('SELECT * FROM events WHERE id>? ORDER BY id',(last['last_event_id'] if last else c.execute('SELECT COALESCE(MAX(id),0) FROM events').fetchone()[0],))]
  meaningful=['status','next_action','owner','due','blocker','evidence','verified_at','focus']
  changes=[]
  if last:
   for p in projects:
    old=previous.get(p['id'])
    if old is None:changes.append(f"New project: {p['name']}")
    else:
     for k in meaningful:
      if str(old.get(k) or '')!=str(p.get(k) or ''):
       changes.append(f"{p['name']}: {k.replace('_',' ')} changed from {old.get(k) or '(empty)'} to {p.get(k) or '(empty)'}")
   for id,p in previous.items():
    if not any(x['id']==id for x in projects):changes.append(f"Project removed: {p['name']}")
  for e in events:
   if e['kind']!='GitHub read-only':continue
   earlier=c.execute('SELECT detail FROM events WHERE project_id=? AND kind=? AND id<? ORDER BY id DESC LIMIT 1',(e['project_id'],e['kind'],e['id'])).fetchone()
   if earlier and earlier['detail']==e['detail']:continue
   name=next((p['name'] for p in projects if p['id']==e['project_id']),'Project')
   changes.append(f"{name}: GitHub source reported {e['detail']}")
  needs=[p for p in projects if p['owner']=='Me' and p['blocker']]
  stamp=datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S_%f')
  path=OUT/f'{stamp}.md'
  lines=['# Mission Control â€” Daily Change Briefing',f'Generated: {utc()}','', '## Changes since previous briefing']
  lines+=['- '+x for x in changes] if changes else ['No verified changes.']
  lines+=['','## Needs your attention']
  lines+=['- '+p['name']+': '+p['blocker']+' â€” Next: '+p['next_action'] for p in needs] if needs else ['No user-owned blockers recorded.']
  lines+=['','## Evidence caveat','GitHub observations are source-reported. Local edits are manually entered. Neither is independent release verification.','No external actions were performed by this briefing.']
  path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
  latest=c.execute('SELECT COALESCE(MAX(id),0) FROM events').fetchone()[0]
  c.execute('INSERT INTO daily_briefings(created,snapshot,last_event_id,report_file) VALUES(?,?,?,?)',(utc(),json.dumps(projects),latest,str(path)))
  c.commit()
  print(json.dumps({'report':str(path),'changes':len(changes),'attention':len(needs)}))
if __name__=='__main__':run()
