import copy
import json
import random
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import plan, audit, revise
from agent import PlanExtraction, run_agent
from language_service import ModelError


def fixture():
    return json.loads(Path('project.json').read_text(encoding='utf-8'))


class EngineTests(unittest.TestCase):
    def test_scenario(self):
        p = fixture()
        r = plan(p)
        self.assertEqual(audit(p,r['tasks']),[])
        self.assertEqual(r['tasks'][-1]['start'],'2026-11-18')
    def test_revise(self):
        p=fixture(); before=copy.deepcopy(p)
        r=revise(p,{'electric':'2026-11-23'},plan(p))
        self.assertEqual(p,before)
        self.assertEqual({x['id'] for x in r['changes']},{'electric','finish'})
    def test_done(self):
        p=fixture(); p['as_of']='2026-11-11'
        p['tasks'][0].update(status='done',actual_start='2026-11-09',actual_end='2026-11-11')
        self.assertEqual(plan(p)['tasks'][0]['end'],'2026-11-11')
    def test_active(self):
        p=fixture(); p['as_of']='2026-11-10'
        p['tasks'][0].update(status='active',actual_start='2026-11-09',remaining_days=1)
        self.assertEqual(plan(p)['tasks'][0]['start'],'2026-11-09')
    def test_invalid_history(self):
        p=fixture(); p['as_of']='2026-11-12'
        p['tasks'][1].update(status='done',actual_start='2026-11-09',actual_end='2026-11-10')
        with self.assertRaises(ValueError): plan(p)
    def test_bad_inputs(self):
        mutations=[lambda p:p['tasks'][0].update(days=True),
                   lambda p:p['tasks'][0].update(after=['finish']),
                   lambda p:p['tasks'][0].update(crew='missing'),
                   lambda p:p['tasks'][0].update(after=['missing'])]
        for mutation in mutations:
            p=fixture(); mutation(p)
            with self.subTest(project=p),self.assertRaises(ValueError): plan(p)
    def test_audit_detects_tampering(self):
        p=fixture(); r=plan(p)['tasks']; r[-1]['start']='2026-11-09'
        self.assertTrue(audit(p,r))
    def test_deadline(self):
        p=fixture(); p['deadline']='2026-11-10'
        self.assertTrue(plan(p)['deadline_missed'])
    def test_agent(self):
        self.assertEqual(run_agent(project=fixture())['status'],'ok')
        self.assertEqual(run_agent()['status'],'needs_input')
    def test_model_questions(self):
        result = PlanExtraction(questions=['Duration?'], project=None)
        with patch('agent.ModelClient') as client:
            client.return_value.request.return_value = result
            self.assertEqual(run_agent(text='repair')['status'], 'needs_input')
    def test_model_requires_confirmation(self):
        p = fixture()
        p['crews'] = [{'id': identifier, **crew} for identifier, crew in p['crews'].items()]
        p['tasks'] = [{'after': [], 'ready': None, 'lag_days': None, **task} for task in p['tasks']]
        result = PlanExtraction.model_validate({'questions': [], 'project': p})
        with patch('agent.ModelClient') as client:
            client.return_value.request.return_value = result
            self.assertEqual(run_agent(text='repair')['status'], 'needs_confirmation')
    def test_model_errors(self):
        for message in ('Облачная модель не ответила вовремя.', 'Модель вернула ответ неподходящего формата.'):
            with self.subTest(message=message), patch('agent.ModelClient') as client:
                client.return_value.request.side_effect = ModelError(message)
                self.assertEqual(run_agent(text='repair'), {'status': 'error', 'message': message})
    def test_lag_is_calendar_time(self):
        p={'start':'2026-11-13','crews':{'a':{},'b':{}},'tasks':[
            dict(id='a',title='A',days=1,crew='a'),
            dict(id='b',title='B',days=1,crew='b',after=['a'],lag_days=2)]}
        self.assertEqual(plan(p)['tasks'][1]['start'],'2026-11-16')
    def test_unavailable_and_holiday(self):
        p={'start':'2026-11-09','holidays':['2026-11-09'],
           'crews':{'a':{'unavailable':['2026-11-10']}},
           'tasks':[dict(id='a',title='A',days=2,crew='a')]}
        self.assertEqual(plan(p)['tasks'][0]['work_dates'],['2026-11-11','2026-11-12'])
    def test_seeded_graphs(self):
        rng=random.Random(42)
        for case in range(100):
            p={'start':'2026-11-09','crews':{'a':{},'b':{}},'tasks':[]}
            for i in range(12):
                p['tasks'].append(dict(id=str(i),title='Task',crew=rng.choice(['a','b']),
                    days=rng.randint(1,5),lag_days=rng.randint(0,3),
                    after=[str(j) for j in range(i) if rng.random()<0.15]))
            r=plan(p)
            with self.subTest(case=case):
                self.assertEqual(audit(p,r['tasks']),[])
                self.assertEqual(r,plan(p))

if __name__=='__main__': unittest.main(verbosity=2)
