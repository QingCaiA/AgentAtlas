"""Build tiny archives independently of the exporter to exercise offline verification."""
from copy import deepcopy
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from agentatlas.packet_check import verify_packet
from agentatlas.store import digest, dump


class PacketCheck(unittest.TestCase):
    def setUp(self):
        raw = '测试\r\ntheorem x : True := by trivial\n'.encode('utf-8-sig')
        sha = digest(raw)
        self.member = 'sources/' + sha + '.lean'
        self.files = {n + '.md': n.encode() for n in (
            'README PROBLEM CLAIMS PROOF FORMALIZATION DEPENDENCIES COUNTEREXAMPLES '
            'VERIFICATION REPRODUCE NOVELTY TRACE INVENTORY').split()}
        self.files[self.member] = raw
        row = dict(file='X.lean', sha=sha, status='included', member=self.member,
                   reason='', kind='lean', line=0, source_sha='', source_file='')
        evidence = dict(kind='lean', file='X.lean', sha=sha, status='included',
                        line=2, end_line=2, declaration='x', note='', ref='')
        trace = dict(id='a', name='X', statement='定理', scope='子类', remaining='一般情况',
                     origin='candidate', evidence=[evidence])
        summary = dict(tracked=4, included=2, omitted=1, unresolved=1, commands=0,
                       mode='review-only')
        card = dict(id='A-TEST', source=sha, trace=[trace], excerpts={'REPRODUCE': []},
                    declarations=[dict(file='X.lean', sha=sha, line=2, citations=[])],
                    inventory=[row, dict(row, file='Y.lean'),
                               dict(row, file='Unused.lean', member='', status='omitted', sha=digest('other')),
                               dict(row, file='absent.py', kind='script', member='', status='unresolved', sha='')],
                    completeness=summary.copy())
        self.packet = dict(schema='review-pack-v2', study=card['id'], rev=123, snapshot=digest('db'),
                           claims=[card], completeness=summary)

    def members(self, packet=None):
        p = self.packet if packet is None else packet
        return {**self.files, 'evidence.json': dump(dict(p, receipt=digest(dump(p)))).encode()}

    @staticmethod
    def zip(files, edit=None):
        buf = io.BytesIO()
        entries = list(files.items())
        sums = ''.join(digest(data) + '  ' + name + '\n' for name, data in sorted(entries))
        entries.append(('SHA256SUMS.txt', sums.encode('ascii')))
        if edit:
            edit(entries)
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for name, data in entries:
                z.writestr(name, data)
        return buf

    def test_path_and_bytes(self):
        buf = self.zip(self.members())
        actual = verify_packet(buf)
        self.assertEqual(actual['status'], 'PASS')
        self.assertEqual(actual['study'], self.packet['study'])
        self.assertEqual(actual['files'], len(self.files) + 2)
        self.assertEqual(actual['sha256'], digest(buf.getvalue()))
        self.assertEqual(actual['completeness'], self.packet['completeness'])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.zip'
            path.write_bytes(buf.getvalue())
            self.assertEqual(verify_packet(path), actual)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_bad_evidence_or_totals_even_with_fresh_checksums(self):
        for field, value in [('member', 'sources/unknown.lean'), ('sha', digest('wrong')),
                             ('status', 'omitted'), ('file', 'X.md')]:
            p = deepcopy(self.packet)
            p['claims'][0]['inventory'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_packet(self.zip(self.members(p)))
        for field, value in [('sha', digest('other')), ('file', 'Missing.lean'), ('line', 3),
                             ('end_line', 3), ('line', True), ('status', 'passed')]:
            p = deepcopy(self.packet)
            p['claims'][0]['trace'][0]['evidence'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_packet(self.zip(self.members(p)))
        for which in ('card', 'packet'):
            p = deepcopy(self.packet)
            unit = p if which == 'packet' else p['claims'][0]
            unit['completeness']['commands'] = 1
            with self.subTest(which=which), self.assertRaises(ValueError):
                verify_packet(self.zip(self.members(p)))

    def test_bad_receipt_legacy_and_duplicate_fields(self):
        files = self.members()
        js = files['evidence.json']
        for replacement in (js.replace(b'"rev":123', b'"rev":124'), b'{"rev":123,' + js[1:],
                            b'{}', b'null', b'{"receipt":', b'\xff'):
            files['evidence.json'] = replacement
            with self.assertRaises(ValueError):
                verify_packet(self.zip(files))

    def test_distinguish_reference_and_target_lines(self):
        rows = self.packet['claims'][0]['inventory']
        rows[0].update(source_file='Y.lean', source_sha=rows[1]['sha'], line=2, target_line=1)
        rows[3].update(source_file='Y.lean', source_sha=rows[1]['sha'], line=0)
        verify_packet(self.zip(self.members()))
        for pos, field, value in [(0, 'source_file', 'Z.lean'), (0, 'source_sha', ''),
                                  (0, 'target_line', 3), (0, 'line', 3), (3, 'line', 3),
                                  (3, 'source_sha', digest('other')), (2, 'line', 2)]:
            p = deepcopy(self.packet)
            p['claims'][0]['inventory'][pos][field] = value
            with self.subTest(pos=pos, field=field), self.assertRaises(ValueError):
                verify_packet(self.zip(self.members(p)))

    def test_missing_extra_and_wrong_source(self):
        for name in ('TRACE.md', 'INVENTORY.md', self.member):
            files = self.members()
            del files[name]
            with self.assertRaises(ValueError):
                verify_packet(self.zip(files))
        for name in ['../outside', 'sources\\extra', 'sources/' + digest('extra') + '.lean',
                     'sources/' + digest('extra') + '.py', self.member]:
            files = self.members()
            files[name] = b'extra'
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_packet(self.zip(files))

    def test_path_aliases_and_checksum_errors(self):
        def symlink(items):
            entry = zipfile.ZipInfo(items[0][0])
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            items[0] = (entry, items[0][1])

        for edit in [symlink, lambda rows: rows.append(rows[0]), lambda rows: rows.pop(),
                     lambda rows: rows.__setitem__(0, ('README.md', b'different')),
                     lambda rows: rows.__setitem__(-1, ('SHA256SUMS.txt', rows[-1][1] * 2))]:
            with warnings.catch_warnings(), self.assertRaises(ValueError):
                warnings.simplefilter('ignore', UserWarning)
                verify_packet(self.zip(self.members(), edit))

    def test_truncated_and_oversize(self):
        b = self.zip(self.members()).getvalue()
        for bad in (b'', b'bad', b[:-64]):
            with self.assertRaises(ValueError):
                verify_packet(io.BytesIO(bad))
        for key in ('_MAX_ZIP', '_MAX_DATA', '_MAX_FILE', '_MAX_MEMBERS'):
            with patch('agentatlas.packet_check.' + key, 1), self.assertRaises(ValueError):
                verify_packet(io.BytesIO(b))
