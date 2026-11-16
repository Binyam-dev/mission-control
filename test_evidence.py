import unittest, tempfile, json, sqlite3, pathlib, sys
import ingest_gmail_evidence as ingest
class TestEvidence(unittest.TestCase):
 def test_dedupe(self):
  x={'project':'Remote Job Applications','title':'Sample job alert','source_url':'https://mail.google.com/mail/u/0/#all/test-mc-sample','observed':'2026-11-16','caveat':'Test fixture, not an actual opportunity'}
  try:
   self.assertEqual(ingest.ingest([x]),1)
   self.assertEqual(ingest.ingest([x]),0)
  finally:
   with sqlite3.connect(ingest.DB) as c:
    c.execute('DELETE FROM events WHERE evidence=?',(x['source_url'],))
    c.execute('DELETE FROM external_evidence WHERE source_url=?',(x['source_url'],))
    c.commit()
 def test_reject_other_source(self):
  self.assertEqual(ingest.ingest([{'project':'Remote Job Applications','title':'Invalid','source_url':'https://evil.example/','observed':'2026-11-16'}]),0)
if __name__=='__main__':unittest.main()
