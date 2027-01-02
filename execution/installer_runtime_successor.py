"""Exact runtime-safety successor of the reviewed ignored-file installer."""
import hashlib
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NAME = 'execution/tablet_preserved_update.py'
BASE = 'b97706da88418ccf69f9c95da8cc7ef7eb72a411'
CANDIDATE = '1bff69c7349b29290d0bf683865bf964def4e892'
OLD = ('acc62d9fc048178f43f13acf15ff31f9ac5ca689649be30744c7011bfb30676a', 19452)
NEW = ('8d20249980d13ea7b1bb3cdd7a3ec4c331797008019622fe03f953eda7b3418c', 21072)


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def git(root, *args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=root, timeout=30)


def blob(root, ref):
    row = git(root, 'ls-tree', '-z', ref, '--', NAME)
    require(re.fullmatch(rb'100644 blob [0-9a-f]{40}\t' + NAME.encode().replace(b'.', rb'\.') + b'\x00', row) is not None,
            'unsafe installer tree entry')
    return git(root, 'show', ref + ':' + NAME)


def pin(raw, expected):
    return (hashlib.sha256(raw).hexdigest(), len(raw)) == expected


def _verify(root, previous, previous_bytes, base, candidate, old_pin, new_pin, successor=None):
    root = Path(root)
    require(all(isinstance(s, str) and re.fullmatch(r'[0-9a-f]{40}', s) for s in (previous, base, candidate)), 'unbound commit')
    git(root, 'merge-base', '--is-ancestor', previous, base)
    git(root, 'merge-base', '--is-ancestor', candidate, 'HEAD')
    require(git(root, 'rev-list', '--parents', '-n', '1', candidate).decode().split() == [candidate, base], 'wrong successor parent')
    require(git(root, 'diff', '--no-renames', '--name-only', '-z', base, candidate) == NAME.encode()+b'\0', 'unexpected successor paths')
    require(blob(root, previous) == blob(root, base) == previous_bytes and pin(previous_bytes, old_pin), 'unreviewed predecessor')
    current = blob(root, candidate)
    require(pin(current, new_pin), 'unreviewed candidate installer')
    if successor is not None:
        next_base, next_candidate, next_pin = successor[:3]
        remaining = successor[3] if len(successor) == 4 else None
        _verify(root, candidate, current, next_base, next_candidate, new_pin, next_pin, remaining)
        return previous_bytes
    if candidate == '6fbb565d04e71e7cfa070e85f75c17f30e5970c1' and blob(root, 'HEAD') != current:
        current = _repository_cutover(root, candidate, current)
    require(blob(root, 'HEAD') == current, 'unreviewed committed installer')
    path = root / NAME
    require(all(not root.joinpath(*Path(NAME).parts[:i]).is_symlink() for i in range(1, len(Path(NAME).parts)+1)) and path.is_file(), 'unsafe live installer')
    require(path.read_bytes() == current, 'unreviewed live installer')
    return previous_bytes


def _repository_cutover(root, predecessor, previous):
    # This multi-file transition has its own exact tree. Earlier one-file steps stay strict.
    parent = '854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
    migration = 'f94ca5a24cecf2127d78f0ca934b3435261faea7'
    require(predecessor == '6fbb565d04e71e7cfa070e85f75c17f30e5970c1', 'wrong installer source')
    git(root, 'merge-base', '--is-ancestor', predecessor, parent)
    git(root, 'merge-base', '--is-ancestor', migration, 'HEAD')
    require(git(root, 'rev-list', '--parents', '-n1', migration).decode().split() == [migration, parent],
            'wrong migration parent')
    require(git(root, 'rev-parse', migration + '^{tree}').strip() ==
            b'2d974cfa128ee0ce37ce3a1890464be3deee628f', 'wrong migration tree')
    require(blob(root, parent) == previous and pin(previous, (
        '16c51910272647fbdff151433a68b63a19cea163e6acd3422e0936f011151a9a', 23037)), 'wrong prior installer')
    migrated = blob(root, migration)
    require(pin(migrated, ('1338753a8e0bc8591b2290e894e526e557eb686cf1171caa67093f197ae85123', 23972)),
            'wrong migrated installer')
    return migrated


def validate_runtime_successor(root, previous, previous_bytes):
    successor = None
    if blob(root, 'HEAD') != blob(root, CANDIDATE):
        successor = ('65faabb229c0fa35b5e577bbe7d21f5f167a6575',
                     '4485de6dfb40fcf1c4ea401cc9a0ef3f4736e50e',
                     ('6c2f9a50afdc9bf586da2044fec8f8ddcfc70b28e808b5ff2954b2f92ebc7e72', 21572))
    if successor is not None and blob(root, 'HEAD') != blob(root, successor[1]):
        recovery = ('485614a58e67742448931b62efe06922d19e0b75',
                    '356cb6b72f43462885b0305b673f9aa5047d9a11',
                    ('f3381976829da57d30ff5753b21663123e1b878bff675577bc5d4f0c0a52b882', 22226))
        if blob(root, 'HEAD') != blob(root, recovery[1]):
            recovery += (('681cf745e6c16bf2162a5d157a5c1c38699e4919',
                          '6fbb565d04e71e7cfa070e85f75c17f30e5970c1',
                          ('16c51910272647fbdff151433a68b63a19cea163e6acd3422e0936f011151a9a', 23037)),)
        successor += (recovery,)
    return _verify(root, previous, previous_bytes, BASE, CANDIDATE, OLD, NEW, successor)


def historical_installer_bytes(root=ROOT):
    # Verify the original lock/ignored-file chain AND current successor before
    # executing the historical fixture. Never select arbitrary historical code.
    from execution.installer_lock_successor import BASE_DIGEST, validate_installer_lock_successor
    require(Path(root).resolve() == ROOT.resolve(), 'unexpected historical root')
    validate_installer_lock_successor(BASE_DIGEST)
    raw = blob(root, BASE)
    require(pin(raw, OLD), 'historical installer pin mismatch')
    return raw
