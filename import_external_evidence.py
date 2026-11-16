from pathlib import Path
import sqlite3,datetime,json
ROOT=Path(__file__).resolve().parent
DB=ROOT/'mission-control.db'
NOW=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
JOBS=[
('Electrical Designer Revit | 100% Remote at Actalent','2026-11-14','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a1db8e38dc02249','Hourly rate $30–$60; remote advertised; salary equivalence and actual employment terms unverified'),
('Designer Electrical at Lockheed Martin','2026-11-15','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a1e102c0e9dfbb8','Remote alert; pay and eligibility unverified'),
('Senior Electrical Detailer (Remote) at BIM Synergistics','2026-11-14','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a1dbe4c5638f2a0','Remote alert; pay and eligibility unverified'),
('CAD Drafter / Designer - Remote at M. Padgett Engineering','2026-11-16','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a1e3875a23b85b9','Remote alert; pay and eligibility unverified')]
LLC=[('Maryland Business Express filing received','2026-10-22','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a1657022cd88a15','Submission received; NOT approval'),('Maryland Business Express payment receipt','2026-10-22','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a165700eca31ae2','Payment does not guarantee acceptance'),('Registered agent correspondence','2026-10-26','https://mail.google.com/mail/u/?authuser=binyam4u%40gmail.com#all/1a178a01b882244e','Agent authorization correspondence; does not establish LLC approval')]
with sqlite3.connect(DB,timeout=15) as c:
 c.row_factory=sqlite3.Row
 c.execute('CREATE TABLE IF NOT EXISTS external_evidence(project_id INTEGER NOT NULL, title TEXT NOT NULL, observed TEXT, source_url TEXT NOT NULL, caveat TEXT NOT NULL, imported TEXT NOT NULL, PRIMARY KEY(project_id,source_url))')
 for name,rows in [('Remote Job Applications',JOBS),('Aden Community Ventures LLC',LLC)]:
  p=c.execute('SELECT id FROM projects WHERE name=?',(name,)).fetchone()
  if p:
   for title,observed,url,caveat in rows:
    c.execute('INSERT OR IGNORE INTO external_evidence VALUES(?,?,?,?,?,?)',(p['id'],title,observed,url,caveat,NOW))
 c.commit()
 print('Imported',c.execute('SELECT count(*) FROM external_evidence').fetchone()[0],'source-linked observations; no applications submitted and no LLC approval asserted')
