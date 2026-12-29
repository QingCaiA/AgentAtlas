from pathlib import Path
from tempfile import TemporaryDirectory
import json,unittest
from agentatlas import frontier,kernel
from agentatlas.service import Service
from agentatlas.store import Store,HOME,dump


def example(name,conclusion,needs=()):
    return dict(study='P',name='Area.'+name,copies=['P'],line=1,sha='file',file='p.lean',
                signature=conclusion,hash=name,premises=needs,conclusion=conclusion)


class Ideas(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(kernel.projection(['A','B','C'],'A'),'L')
        self.assertEqual(kernel.projection(['A','B','C'],'B'),'RL')
        self.assertEqual(kernel.projection(['A','B','C'],'C'),'RR')
        with self.assertRaises(ValueError):kernel.projection(['P','P'],'P')
        with self.assertRaises(ValueError):kernel.projection(['L','R'],'P')
    def test_additive(self):
        text='theorem t (x : Valid g) (s : Bound g m) : Bound g (m+9)'
        self.assertEqual(list(frontier.steps(text)),[('Bound',9,'m')])
        self.assertNotIn(('Bound',9,'m'),frontier.steps(text.replace('(m+9)','(t+9)')))
    def test_same_witness(self):
        stem='∃ e : Fin k → ℕ, (∑ i, e i) = n.choose 2 ∧ (∃ c : Fin n → Fin n → Fin k, Realizes e c) ∧ ∀ c : Fin n → Fin n → Fin k, Realizes e c → ∀ S, '
        a=example('one',stem+'Blue c S')
        b=example('two',stem+'Green c S')
        self.assertEqual(len(list(frontier.shared_witness([a,b]))),1)
        self.assertFalse(list(frontier.shared_witness([a,a])))
        c=example('three',(stem+'Other c S').replace('Realizes','Different'))
        self.assertFalse(list(frontier.shared_witness([a,c])))
    def test_guard_relaxation(self):
        old=example('old','∃ P : T, Good P ∧ Fast P ∧ Stops P 10',['Graph'])
        other=example('restricted',old['conclusion'][:-2]+'8',['Graph','Extra'])
        x=list(frontier.bound_variants([old,other]))
        self.assertEqual(x[0]['targets']['removed'],['Extra'])
        broad=example('done',other['conclusion'],['Graph'])
        self.assertFalse(list(frontier.bound_variants([old,other,broad])))
        retained=list(frontier.bound_variants([old,other,broad],{x[0]['id']}))
        self.assertEqual([r['id'] for r in retained],[x[0]['id']])
        self.assertEqual(retained[0]['status'],'prior_alert')
        self.assertEqual(retained[0]['evidence'][-1]['name'],broad['name'])
        self.assertFalse(list(frontier.bound_variants([old,other,broad],{'Q-unrelated'})))
        separate=example('unrelated',other['conclusion'].replace(' : T',' : S'),['Graph'])
        self.assertFalse(list(frontier.bound_variants([old,separate])))
    def test_receipt_fail_closed(self):
        with TemporaryDirectory() as wd:
            out=kernel.save_checks(wd,dict(snapshot='x',results=[]))
            self.assertEqual(kernel.read_receipt(out)['results'],[])
            raw=json.loads(out.read_text(encoding='utf8'))
            raw['results']=[{'status':'verified'}]
            out.write_text(dump(raw),encoding='utf8')
            with self.assertRaises(ValueError):kernel.read_receipt(out)
    def test_empty_workspace(self):
        with TemporaryDirectory() as wd:
            api=Service(Store(wd,create=True))
            self.assertFalse(api.call('checks')['available'])
            self.assertFalse(api.call('questions')['results'])
            self.assertEqual(api.store.read()['rev'],0)
    def test_untrusted_proposals_not_accepted(self):
        with TemporaryDirectory() as wd:
            st=Store(wd,create=True)
            api=Service(st)
            with self.assertRaises(ValueError):
                api.call('apply',actor='a',reason='x',base=0,changes=[dict(kind='claim',key='A',value=dict(statement='a',resolves='bad'))])
            self.assertEqual(st.read()['rev'],0)
    def test_find_closed_and_prior(self):
        rows=[dict(id='Q-1',status='local_result',kind='repeat',evidence=[{'copies':['A-R21-Z']}]),
              dict(id='Q-2',status='prior_alert',kind='witness',evidence=[{'copies':['A-R212-Z']}])]
        self.assertEqual(frontier.view(rows,5,key='R21')['total'],1)
        self.assertEqual(frontier.view(rows,5,mode='local_result')['results'][0]['id'],'Q-1')
