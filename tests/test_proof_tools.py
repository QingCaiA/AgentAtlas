from pathlib import Path
import shutil,tempfile,unittest
from agentatlas.store import Store,HOME,dump
from agentatlas.service import Service
from agentatlas.proof_tools import REVIEW


class Empty(unittest.TestCase):
    def test_no_source(self):
        with tempfile.TemporaryDirectory() as folder:
            api=Service(Store(folder,create=True))
            self.assertEqual(api.call('tools')['total'],0)
            self.assertEqual(api.call('tools',mode='lean')['total'],0)
            for args in (dict(advice=True),dict(trial='data'),dict(target='R16')):
                with self.assertRaises(ValueError):
                    api.call('tools',**args)
