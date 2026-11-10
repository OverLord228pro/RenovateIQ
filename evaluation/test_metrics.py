import json
import unittest
from pathlib import Path
from .run import score,summarize
class Tests(unittest.TestCase):
 def setUp(self):self.c=dict(expected=dict(length=5,width=4,height=2.7),expected_action='accept')
 def test_correct(self):self.assertTrue(score(self.c,json.dumps(self.c['expected']),True)['exact_match'])
 def test_wrong(self):self.assertFalse(score(self.c,'{"length":4,"width":5,"height":2.7}',True)['exact_match'])
 def test_unknown(self):
  self.c['expected']['height']=None;self.c['expected_action']='clarify';s=score(self.c,json.dumps(self.c['expected']),False);self.assertTrue(s['exact_match']);self.assertTrue(s['action_correct'])
 def test_invented(self):
  self.c['expected']['height']=None;self.assertEqual(score(self.c,'{"length":5,"width":4,"height":3}',True)['invented_fields'],1)
 def test_api(self):
  self.c['expected_action']='clarify';self.assertFalse(score(self.c,None,False,True)['action_correct'])
 def test_invalid(self):
  for raw in ['bad','[]','{}','{"length":true,"width":4,"height":2.7}']:
   with self.subTest(raw=raw):self.assertFalse(score(self.c,raw,False)['exact_match'])
 def test_dataset(self):
  cases=json.loads(Path(__file__).with_name('rooms.json').read_text(encoding='utf-8'));self.assertEqual(len(cases),30);self.assertEqual(len({c['id'] for c in cases}),30)
  for c in cases:
   accept=all(v is not None and 0<v<=500 for v in c['expected'].values());self.assertEqual(c['expected_action'],'accept' if accept else 'clarify');self.assertTrue(score(c,json.dumps(c['expected']),accept)['exact_match'])
 def test_denominator(self):
  rows=[dict(expected=self.c['expected'],api_error=e,latency_seconds=1,score=score(self.c,None if e else json.dumps(self.c['expected']),not e,e)) for e in [False,True]]
  self.assertEqual(summarize(rows)['exact_match_rate'],.5)
if __name__=='__main__':unittest.main()
