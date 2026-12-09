import copy
import itertools
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from exercise_bank import grade5_reasoning as g


class ReasoningFormsTests(unittest.TestCase):
    def test_independent_enumeration(self):
        # Public synthetic test counters only; never issued as assessment sessions.
        for n in range(256):
            f = g.generate(f'{n:032x}')
            k = g.oracle(f)
            cards, tests = f['labels'], f['tests']
            rows = f['rows']
            for values in itertools.product(('yes','no','?'), repeat=4):
                # Independent truth-vector enumeration, not the oracle filter.
                expected = set(cards)
                for t,v in zip(tests, values):
                    if v != '?':
                        expected -= {c for c in cards if rows[c][t] != v}
                self.assertEqual(expected, set(g.compatible(f,list(zip(tests,values)))))
            for t in tests:
                self.assertEqual([], g.compatible(f, [(t,'yes'),(t,'no')]))
                self.assertLess(len({rows[c][t] for c in cards}),4)
            # Independent exhaustive depth-two decision policies.
            successes = 0
            for a,b,c in itertools.product(tests,repeat=3):
                results = [(rows[x][a],rows[x][b if rows[x][a]=='yes' else c]) for x in cards]
                successes += len(set(results)) == 4
            self.assertGreater(successes,0)
            self.assertEqual(2,k['lower'])
            self.assertEqual(2,g.optimal_depth(f))
            for card in cards:
                row = rows[card]
                a,b,s = f['primary'],f['secondary'],f['rare']
                count = 1
                if row[s] != f['rare_value']:
                    count = 2
                    if sum(rows[x][s]==row[s] and rows[x][a]==row[a] for x in cards)>1:
                        count = 3
                self.assertEqual(count,k['slow_counts'][card])
                self.assertEqual(2,k['fast_counts'][card])
            self.assertEqual([1,2,3,3],sorted(k['slow_counts'].values()))
            self.assertEqual(2,len(k['missing']))
            self.assertEqual(1,len(k['resolved']))
            self.assertEqual([],k['conflict'])
            self.assertEqual(2,len(k['distinguishing']))
            # Walk source parents independently and verify direct observations.
            by_id = {r['id']:r for r in f['records']}
            trace = k['trace']
            self.assertEqual(f['trace'],trace[0])
            self.assertEqual('observation',by_id[trace[-1]]['kind'])
            self.assertEqual(len(trace),len(set(trace)))
            for child,parent in zip(trace,trace[1:]):
                self.assertEqual(parent,by_id[child]['parent'])
            self.assertEqual({r['id'] for r in f['records'] if r['kind']=='observation'},
                             {x for xs in k['origins'].values() for x in xs})

    def test_rubric_all_omissions_and_errors(self):
        f=g.generate('0'*32); k=g.oracle(f)
        judgments={c:'demonstrated' for cs in g.RUBRIC.values() for c in cs}
        responses={**k,'tree':k['fast_tree'],'unresolved':k['missing']}
        self.assertTrue(all(g.outcome_passes(g.review(f,responses,judgments)).values()))
        for outcome,cs in g.RUBRIC.items():
            for component in cs:
                with self.subTest(component=component):
                    omitted=dict(judgments); omitted.pop(component)
                    self.assertFalse(g.outcome_passes(g.review(f,responses,omitted))[outcome])
                    wrong=dict(judgments); wrong[component]='not yet demonstrated'
                    self.assertFalse(g.outcome_passes(g.review(f,responses,wrong))[outcome])
                    if component not in g.HUMAN:
                        omitted=dict(responses); omitted.pop(component)
                        self.assertFalse(g.outcome_passes(g.review(f,omitted,judgments))[outcome])
                        wrong=dict(responses); wrong[component]=None
                        self.assertFalse(g.outcome_passes(g.review(f,wrong,judgments))[outcome])
        wrong=dict(responses, missing=k['resolved'])
        self.assertFalse(g.outcome_passes(g.review(f,wrong,judgments))['P2'])
        wrong=dict(responses, conflict=k['missing'])
        self.assertFalse(g.outcome_passes(g.review(f,wrong,judgments))['P2'])
        wrong=dict(responses, lower=True)
        self.assertFalse(g.outcome_passes(g.review(f,wrong,judgments))['P3'])
        wrong=dict(responses,claim_is_observation=0)
        self.assertFalse(g.outcome_passes(g.review(f,wrong,judgments))['P1'])

    def test_tree_mutations_and_alternatives(self):
        f=g.generate('1'*32); k=g.oracle(f)
        alternate=g.build_tree(f,[f['primary'],f['tests'][2]])
        self.assertTrue(g.component_matches(f,k,'tree',alternate))
        wrong=copy.deepcopy(k['fast_tree']); del wrong['no']
        self.assertFalse(g.component_matches(f,k,'tree',wrong))
        wrong=copy.deepcopy(k['fast_tree']); wrong['yes'],wrong['no']=wrong['no'],wrong['yes']
        self.assertFalse(g.component_matches(f,k,'tree',wrong))
        wrong=copy.deepcopy(k['fast_tree']); wrong['yes']['test']=f['primary']
        self.assertFalse(g.component_matches(f,k,'tree',wrong))
        self.assertFalse(g.component_matches(f,k,'tree',k['slow_tree']))
        wrong=copy.deepcopy(k['fast_tree']); wrong['test']=[]
        self.assertFalse(g.component_matches(f,k,'tree',wrong))

    def test_access_equivalence(self):
        for n in range(64):
            f=g.generate(f'{n:032x}')
            table=g.render_learner(f); linear=g.render_learner(f,True)
            a=table.splitlines(); b=linear.splitlines()
            table_rows=[line for line in a if line.startswith('| ')][2:]
            reconstructed=[]
            for row in table_rows:
                card,*values=row.strip('| ').split(' | ')
                reconstructed.append('- '+card+': '+'; '.join(t+': '+v for t,v in zip(f['tests'],values))+'.')
            self.assertEqual(reconstructed,[line for line in b if any(line.startswith('- '+c+':') for c in f['labels'])])
            self.assertEqual([line for line in a if not line.startswith('| ')],
                             [line for line in b if line not in reconstructed])
            self.assertNotIn(f'{n:032x}',table+linear)
            self.assertNotIn('teacher.md',table+linear)

    def test_private_replay_and_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(g.secrets,'token_hex',return_value='2'*32):
                first=g.new_session(root,'first')
                self.assertEqual(first,g.resume_session(root,'first'))
                with self.assertRaises(ValueError): g.new_session(root,'second')
            second=g.new_session(root,'second')
            self.assertNotEqual((first/'learner.md').read_bytes(),(second/'learner.md').read_bytes())
            for directory in (first,second):
                self.assertEqual(0o700,directory.stat().st_mode & 0o777)
                for p in directory.iterdir(): self.assertEqual(0o600,p.stat().st_mode & 0o777)
                m=json.loads((directory/'session.json').read_text())
                self.assertNotIn(m['seed'],(directory/'learner.md').read_text())
            (first/'teacher.md').write_text('changed')
            with self.assertRaises(ValueError): g.resume_session(root,'first')
            (root/g.DB).unlink()
            with self.assertRaises(ValueError): g.new_session(root,'third')
            with self.assertRaises(OSError): g.resume_session(root,'second')

    def test_packet_fingerprints_ignore_display_order(self):
        f=g.generate('3'*32)
        self.assertEqual(g.bundle('3'*32),g.bundle('3'*32))
        altered=copy.deepcopy(f)
        altered['record_order'].reverse(); altered['labels'].reverse()
        self.assertEqual(g.fingerprints(f),g.fingerprints(altered))
        altered['context']='different fictional object'
        self.assertEqual(1,len(set(g.fingerprints(f)) & set(g.fingerprints(altered))))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(g,'generate',return_value=f):
                g.new_session(root,'first')
            with patch.object(g,'generate',return_value=altered):
                with self.assertRaises(ValueError): g.new_session(root,'second')

    def test_reject_unsafe_paths_and_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            root.chmod(0o755)
            with self.assertRaises(ValueError): g.new_session(root,'one')
            root.chmod(0o700)
            with self.assertRaises(ValueError): g.new_session(root,'../escape')
            (root/'.git').mkdir()
            with self.assertRaises(ValueError): g.new_session(root,'one')
            (root/'.git').rmdir()
            (root/g.DB).symlink_to(root/'missing')
            with self.assertRaises(ValueError): g.new_session(root,'one')


if __name__ == '__main__':
    unittest.main()
