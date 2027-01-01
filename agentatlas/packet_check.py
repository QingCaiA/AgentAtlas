"""Offline consistency checks for a local review ZIP. Never extract, import, or run a member."""
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import struct
import zipfile
import zlib

from .store import digest, dump, require


_SUMS = 'SHA256SUMS.txt'
_REQUIRED = set(('README.md evidence.json PROBLEM.md CLAIMS.md PROOF.md FORMALIZATION.md '
                 'DEPENDENCIES.md COUNTEREXAMPLES.md VERIFICATION.md REPRODUCE.md NOVELTY.md '
                 'TRACE.md INVENTORY.md').split())
_HEX = re.compile(r'[a-f0-9]{64}')
_NEWLINE = re.compile(r'\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]')
_SOURCE = re.compile(r'sources/([a-f0-9]{64})\.(md|markdown|txt|tex|lean|csv|pdf)')
_STATES = {'included', 'omitted', 'unresolved', 'ambiguous', 'mismatch'}
_COUNTS = ('tracked', 'included', 'omitted', 'unresolved', 'commands')
_MIB = 1024 * 1024
_MAX_ZIP = 256 * _MIB
_MAX_DATA = 384 * _MIB
_MAX_FILE = 64 * _MIB
_MAX_MEMBERS = 8192


def _object(pairs):
    # Avoid different readers interpreting duplicate keys as different versions.
    result = dict(pairs)
    require(len(result) == len(pairs), '证据 JSON 有重复字段')
    return result


def _read(z, name):
    # Bound the inflater even for malformed headers. No member is extracted to disk.
    info = z.getinfo(name)
    with z.open(info) as reader:
        data = reader.read(info.file_size + 1)
    require(len(data) == info.file_size, '归档成员长度异常')
    return data


def _contents(z):
    infos = z.infolist()
    require(len(infos) <= _MAX_MEMBERS and sum(i.file_size for i in infos) <= _MAX_DATA,
            '送审包文件数量或展开体积超过限制')
    names = set()
    for i in infos:
        name = i.filename
        require(name == i.orig_filename and name not in names and
                (name in _REQUIRED or name == _SUMS or _SOURCE.fullmatch(name)),
                '送审包包含不允许的路径或重复成员')
        names.add(name)
        require(not (i.flag_bits & 1) and not i.is_dir() and
                stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG) and
                i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                '不支持加密、链接、特殊文件或此压缩格式')
        limit = {_SUMS: 2 * _MIB, 'evidence.json': 32 * _MIB}.get(name, _MAX_FILE)
        require(i.file_size <= limit, '送审包单项体积超过限制')

    require({_SUMS, 'evidence.json'} <= names, '缺少 SHA256SUMS.txt 或 evidence.json')
    checks = {}
    for line in _read(z, _SUMS).decode('ascii').splitlines():
        sha, sep, name = line.partition('  ')
        require(sep and _HEX.fullmatch(sha) and name not in checks, '摘要清单格式异常或有重复项')
        checks[name] = sha
    require(set(checks) == names - {_SUMS}, '归档和摘要清单的成员不一致')
    counts = {}
    for name, sha in checks.items():
        raw = _read(z, name)
        require(digest(raw) == sha, '文件摘要不符：' + name)
        source = _SOURCE.fullmatch(name)
        if source:
            require(source[1] == sha, '附件内容与文件名中的摘要不一致')
            # Match adapter.blob(...).splitlines() without allocating one string per line.
            if source[2] != 'pdf':
                text = raw.decode('utf-8-sig', errors='replace')
                count = sum(1 for _ in _NEWLINE.finditer(text))
                counts[name] = count + int(bool(text) and not _NEWLINE.fullmatch(text[-1]))
            else:
                counts[name] = 0
        elif name == 'evidence.json':
            packet = json.loads(raw.decode('utf-8'), object_pairs_hook=_object)
    require(isinstance(packet, dict), '证据索引格式异常')
    require(packet.get('schema') == 'review-pack-v2',
            '旧版或不支持的送审包，请选择原快照重新导出 v2 后核对')
    require(_REQUIRED <= names, '送审包缺少必要的审阅文档')
    return packet, counts


def _position(row, lines):
    start = row.get('line', 0)
    end = row.get('end_line', 0)
    require(type(start) is int and type(end) is int and start >= 0 and
            (end == 0 or 0 < start <= end), '证据行段格式异常')
    if lines is not None:
        require(max(start, end) <= lines, '证据行段超出已附原件')


def _summary(summary, expected):
    require(summary['mode'] == 'review-only' and all(
        type(summary[k]) is int and summary[k] == expected[k] for k in _COUNTS),
        '完整性统计与实际清单不符')


def _card(card, lines, used):
    items = card['inventory']
    commands = card['excerpts']['REPRODUCE']
    require(isinstance(items, list) and isinstance(commands, list), '文件清单或复算节选格式异常')
    totals = dict.fromkeys(_COUNTS, 0)
    totals.update(tracked=len(items), commands=len(commands))
    available = {}
    entries = set()
    for row in items:
        status = row['status']
        require(status in _STATES, '文件附件状态异常')
        entries.add((row['file'], row['sha'], status))
        if status != 'included':
            require(row['member'] == '', '未附条目含有附件路径')
            totals['omitted' if status == 'omitted' else 'unresolved'] += 1
            continue
        member, file, sha = row['member'], row['file'], row['sha']
        require(member in lines and _HEX.fullmatch(sha) and re.fullmatch(r'[^\\/:]+[.][A-Za-z]+',file) and
                member == 'sources/' + sha + '.' + file.rsplit('.', 1)[-1].lower(),
                '随包附件与清单中的名称或摘要不一致')
        available[file, sha] = lines[member]
        used.add(member)
        totals['included'] += 1

    # A reference can precede its source in the manifest, so resolve only after indexing all
    # included objects. The citation line belongs to the referrer, not its target.
    for row in items:
        ref = row['source_file'], row['source_sha']
        if any(ref):
            require(ref in available, '引用来源未对应到本条登记的随包附件')
            _position(row, available[ref])
        else:
            require(ref == ('', ''), '引用来源标识异常')
            _position(row, 0)
        if row['status'] == 'included':
            _position({'line': row.get('target_line', 0)}, available[row['file'], row['sha']])

    def check_anchor(row):
        key = row['file'], row['sha']
        require(key in available, '原文或声明未对应到本条登记的随包附件')
        _position(row, available[key])

    for row in card.get('declarations', []):
        check_anchor(row)
        for citation in row.get('citations', []):
            check_anchor(citation)
    for rows in card['excerpts'].values():
        for row in rows:
            check_anchor(row)
    require(isinstance(card['trace'], list), '证据追溯格式异常')
    for trace in card['trace']:
        require(trace['origin'] in ('candidate', 'registered') and isinstance(trace['evidence'], list),
                '证据追溯来源或证据列表异常')
        for item in trace['evidence']:
            require((item['file'], item['sha'], item['status']) in entries,
                    '证据的文件、摘要与状态未对应到本条登记清单')
            if item['status'] == 'included':
                check_anchor(item)
            else:
                _position(item, None)
    _summary(card['completeness'], totals)
    return totals


def _verify(stream):
    require(0 < stream.seek(0, 2) <= _MAX_ZIP, '送审 ZIP 为空或超过体积限制')
    stream.seek(0)
    archive_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    stream.seek(0)
    with zipfile.ZipFile(stream) as z:
        packet, lines = _contents(z)
        files = len(z.infolist())
    receipt = packet.pop('receipt')
    require(receipt == digest(dump(packet)), '送审证据回执摘要不符')
    study, rev, cards = packet['study'], packet['rev'], packet['claims']
    require(isinstance(study, str) and study and type(rev) is int and rev >= 0 and
            _HEX.fullmatch(packet['snapshot']) and isinstance(cards, list) and cards and
            cards[0]['id'] == study, '送审主条目或版本信息不符')
    used = set()
    totals = dict.fromkeys(_COUNTS, 0)
    for card in cards:
        for k, value in _card(card, lines, used).items():
            totals[k] += value
    require(used == set(lines), '归档含未列入证据清单的附件')
    _summary(packet['completeness'], totals)
    return dict(status='PASS', study=study, rev=rev, receipt=receipt, files=files,
                sha256=archive_sha, completeness=dict(totals, mode='review-only'),
                notice='仅核对包内文件、摘要、行号与清单的一致性。未认证来源或复验证明，未附与待核项目见完整性统计。')


def verify_packet(path):
    """Accept a local Path or BytesIO. PASS means internal consistency, not authentication."""
    try:
        if isinstance(path, io.BytesIO):
            return _verify(path)
        with Path(path).open('rb') as stream:
            return _verify(stream)
    except (ValueError, OSError, EOFError, TypeError, KeyError, AttributeError, IndexError,
            RuntimeError, OverflowError, zipfile.BadZipFile, zlib.error, struct.error) as err:
        if type(err) is ValueError:
            raise
        raise ValueError('送审包损坏、格式异常或无法读取') from err
