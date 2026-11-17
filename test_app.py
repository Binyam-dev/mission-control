import unittest, tempfile, pathlib, os, json, urllib.request, re, sqlite3
BASE='http://127.0.0.1:18766'
def request(path,payload=None):
 html=urllib.request.urlopen(BASE).read().decode()
 token=re.search(r"const TOKEN='([^']+)'",html).group(1)
 headers={'X-Mission-Token':token,'Content-Type':'application/json'}
 data=json.dumps(payload).encode() if payload is not None else None
 try: return json.load(urllib.request.urlopen(urllib.request.Request(BASE+'/api/'+path,data=data,headers=headers),timeout=15))
 except urllib.error.HTTPError as e: print('API ERROR:',e.read().decode()); raise
class TestMissionControl(unittest.TestCase):
 def test_six_projects(self):
  state=request('state')
  self.assertEqual(len(state['projects']),6)
  self.assertEqual({x['name'] for x in state['projects']},{'Errio','AdenEats','AdenClean','EOL Engineering','Remote Job Applications','Aden Community Ventures LLC'})
 def test_briefing(self):
  result=request('briefing',{})
  self.assertIn('changes',result)
  self.assertIn('attention',result)
 def test_unauthenticated_rejected(self):
  with self.assertRaises(urllib.error.HTTPError) as ctx:urllib.request.urlopen(BASE+'/api/state')
  self.assertEqual(ctx.exception.code,403)
 def test_focus_limit(self):
  s=request('state')['projects']; old={p['id']:p['focus'] for p in s}
  try:
   for p in s[:2]:request('update',{'id':p['id'],'focus':1})
   with self.assertRaises(urllib.error.HTTPError) as ctx:request('update',{'id':s[2]['id'],'focus':1})
   self.assertEqual(ctx.exception.code,409)
  finally:
   for p in s[:3]:request('update',{'id':p['id'],'focus':old[p['id']]})
 def test_external_sources_visible(self):
  state=request('state')
  self.assertGreaterEqual(len(state.get('external_evidence',[])),7)
  self.assertTrue(any(x['name']=='EOL' and x['status'] in ('source-reported','unavailable') for x in state.get('integration_checks',[])))
  self.assertTrue(any(x['name']=='AdenClean' for x in state['projects']))
 def test_source_sync_idempotent(self):
  import subprocess,sqlite3
  root=pathlib.Path(__file__).resolve().parent
  subprocess.run(['python',str(root/'sync_sources.py')],check=True,capture_output=True,timeout=90)
  with sqlite3.connect(root/'mission-control.db') as c:
   before=c.execute("SELECT count(*) FROM events WHERE kind='GitHub read-only'").fetchone()[0]
   snapshots=c.execute('SELECT count(*) FROM source_snapshots').fetchone()[0]
  self.assertGreaterEqual(snapshots,3)
  subprocess.run(['python',str(root/'sync_sources.py')],check=True,capture_output=True,timeout=90)
  with sqlite3.connect(root/'mission-control.db') as c:
   after=c.execute("SELECT count(*) FROM events WHERE kind='GitHub read-only'").fetchone()[0]
  self.assertEqual(before,after)
 def test_read_only_github(self):
  result=request('sync',{'id':1})
  self.assertTrue(result['ok'])
  self.assertIn('Open PRs:',result['detail'])
if __name__=='__main__':unittest.main(verbosity=2)

