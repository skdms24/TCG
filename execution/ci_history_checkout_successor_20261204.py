"""Exact full-history checkout successor; preserves the V646 immutable pin."""
import hashlib,json,re,subprocess
from pathlib import Path
from execution.git_validation_cache import head_validation_request
from execution.event_validation_reads_20261123 import live_request,read_live
from execution.successor_git_reads_20261122 import read
ROOT=Path(__file__).resolve().parents[1]
EXPECTED={'base': '1e3213f4d6ded740b032d724318f9a445f275af9',
 'candidate': 'd5a5d44ea150cc833795830da7e769ef47e8157f',
 'before': {'.github/workflows/repository-integrity-guard.yml': {'sha256': 'a48de0532132d8c381b79dceb23e133e84045d496e5118906973463843d7921e',
                                                                 'bytes': 10848},
            'execution/tablet_feature_review_successor_20261203.py': {'sha256': '42da33da31635547ea86e453dd73b8991885a2656bed338ee00d66a7e6ffc155',
                                                                      'bytes': 17110},
            'execution/workspace_review_successor_v1018.py': {'sha256': '0a477706ffa9db64792e8c5a90633b9bdbc78e24788d02c92f2ef686624b479e',
                                                              'bytes': 4940},
            'integrity_manifest.json': {'sha256': 'd5c19b4ffd68d04fb83cb52b4eeb96563733bf0eb9b7cee2f05ca6825210913a',
                                        'bytes': 327467}},
 'files': {'.github/workflows/repository-integrity-guard.yml': {'sha256': 'd040b3af788f1abe83f3917ae583c26b2822aafeb5d03a060a8a9a88facdb6af',
                                                                'bytes': 10873},
           'execution/tablet_feature_review_successor_20261203.py': {'sha256': '839c3550abcd6ddaf763953abb9ae7ed3e47e648af7804ff84dfcdd3465c7d15',
                                                                     'bytes': 17194},
           'execution/workspace_review_successor_v1018.py': {'sha256': 'd8a32c34db0db836e3732666edf41a4a62568947111cee42f95007788e323db5',
                                                             'bytes': 5020},
           'integrity_manifest.json': {'sha256': '45ff47c4b5e0c9db0431375cfc5a0ea5b467aebf41adf529d9acdfe472451b8a',
                                       'bytes': 327467}}}

def git(*args):return read(ROOT,'--no-replace-objects',*args)
def checked(raw,pin):
    assert len(raw)==pin['bytes'] and hashlib.sha256(raw).hexdigest()==pin['sha256']
    return raw
def _checked_audit_linkage(name, old_pin, raw):
    """Only the exact reviewed helper may extend the full-history checkout."""
    from execution import tablet_audit_successor_20261206 as audit
    audit.exact_audit_pins()  # Also validates the runtime tree, CSP and first manifest.
    linking_tree = "c8ee9c803ee492c474d69aaca02b80ede196ef76"
    rows = [row.split() for row in git("log", "--ancestry-path", "--max-count=256",
           "--format=%H %T %P", audit.BASE + "..HEAD").decode().splitlines()]
    parent, = [row[0] for row in rows if row[1:] == [audit.TREE, audit.BASE]]
    linked, = [row[0] for row in rows if row[1:] == [linking_tree, parent]]
    pathset = {name, audit.prior.MANIFEST, "execution/feature_fix_successor_20261205.py",
               "execution/tablet_audit_successor_20261206.py",
               "execution/tests/test_feature_fix_successor_20261205.py"}
    actual = set(git("diff", "--no-renames", "--name-only", "-z", parent, linked).decode().split("\0"))
    assert actual == pathset | {""}, "unexpected audit linkage inventory"
    checked(audit.prior._regular(parent, name), old_pin)
    committed = audit.prior._regular(linked, name)
    if raw != committed:
        # Permit only the exact follow-up that checks checkout identity.
        cursor = linked
        for tree in ("8f27e507f346b69b6a272ccefb4e413fd6a3f267",
                     "3db3c6472a459fa7e813a860014179cbb5d2fea6",
                     "cf279526dbceacea42730a44ba924e6bf110ac2c"):
            previous = cursor
            matches = [row[0] for row in rows if row[1:] == [tree, cursor]]
            assert len(matches) == 1, "unreviewed checkout audit follow-up"
            cursor = matches[0]
        corrected = set(git("diff", "--no-renames", "--name-only", "-z",
                            previous, cursor).decode().split("\0"))
        assert corrected == {name, audit.prior.MANIFEST, ""}
        assert audit.prior._regular(previous, name) == committed
        committed = audit.prior._regular(cursor, name)
    assert raw == committed, "unreviewed checkout audit linkage"
    return audit.prior._digest(committed)


def _verify_v63_workspace(name, raw):
    """Bind the original V59 helper and the V63 guard proof to their own trees."""
    assert name == "execution/workspace_review_successor_v1018.py"
    parent = "4cf5b8b363180363d79a92720240bb6ffbe4e0e2"
    candidate = "826cfdc29b01e5c211a08db3943b04dd4d70c5db"
    tree = "113f25555727df444658e84e439c4c6dad8eccf3"
    assert git("log", "-1", "--format=%P %T", candidate).decode().split() == [parent, tree]
    git("merge-base", "--is-ancestor", candidate, "HEAD")
    for ref, blob, size, digest in (
        (parent, "85afa757d9ff5ea62f5c1d6b2daaa30605f09354", 7496,
         "1cb879596f43aa9baf8a17c97dddd5ceab5abc41fd6232ee2303b0c6ff78e7ff"),
        (candidate, "f76a8120ded0b6b5425f747dc69ced36acb1d0d5", 8960,
         "b69785771307d2584f7c8b9d938b25917ecf2aaaef55588bbfca2f4331d48ec5"),
    ):
        expected = f"100644 blob {blob}\t{name}\0".encode()
        assert git("ls-tree", "-z", ref, "--", name) == expected
        pin = {"bytes": size, "sha256": digest}
        data = checked(git("show", ref + ":" + name), pin)
        assert json.loads(git("show", ref + ":integrity_manifest.json"))["files"][name] == pin
        if ref == candidate:
            assert raw == data
            assert git("ls-tree", "-z", "HEAD", "--", name) == expected


@head_validation_request()
@live_request
def validate_history_checkout(name,prior_digest,*,repo=None):
    assert repo is None or Path(repo).resolve() == ROOT, 'cross-checkout history proof borrowing'
    e=EXPECTED
    assert name=='.github/workflows/repository-integrity-guard.yml'
    assert prior_digest==e['before'][name]['sha256']
    base,candidate=e['base'],e['candidate']
    headers=git('cat-file','-p',candidate).split(b'\n\n',1)[0].splitlines()
    assert [x[7:].decode() for x in headers if x.startswith(b'parent ')]==[base]
    git('merge-base','--is-ancestor',candidate,'HEAD')
    assert git('diff','--no-renames','--name-only','-z',base,candidate).decode().split('\0')==sorted(e['files'])+['']
    old={n:checked(git('show',base+':'+n),p) for n,p in e['before'].items()}
    new={n:checked(git('show',candidate+':'+n),p) for n,p in e['files'].items()}
    old_manifest=json.loads(old['integrity_manifest.json']);new_manifest=json.loads(new['integrity_manifest.json'])
    for n,p in e['files'].items():
        if n!='integrity_manifest.json':old_manifest['files'][n]=p
    assert old_manifest==new_manifest
    manifest=ROOT/'integrity_manifest.json'
    assert not manifest.is_symlink()
    manifest_raw=read_live(manifest);assert manifest_raw==git('show','HEAD:integrity_manifest.json')
    current=json.loads(manifest_raw)['files']
    for n,p in e['files'].items():
        if n=='integrity_manifest.json':continue
        target=ROOT/n
        for part in (target,*target.parents):
            assert not part.is_symlink()
            if part==ROOT:break
        raw=read_live(target)
        if n=='execution/tablet_feature_review_successor_20261203.py' and raw!=new[n]:
            # The BOX attestation delegates only the changed source path. The
            # full-history workflow and all other older helper pins stay exact.
            from execution.feature_fix_successor_20261205 import BASE as fix_base, reviewed_fix_paths
            descendant={'sha256': 'cb652e13a43dc0a26e3c2a7ac894d6bf7726c9e4983b358f19d40f685044c174', 'bytes': 17724}
            if raw == checked(git('show', "74991d30d9b1d1abe07d8b9dcfdd7be738bc5589:"+n), descendant):
                checked(raw, descendant)
            else:
                descendant = _checked_audit_linkage(n, descendant, raw)
            assert raw==git('show','HEAD:'+n) and current[n]==descendant
            assert reviewed_fix_paths(['box_knowledge_stats.js'],source=fix_base)==['box_knowledge_stats.js']
        elif n=='execution/workspace_review_successor_v1018.py' and raw!=new[n]:
            from execution import browser_ci_repair_successor_20261206 as repair
            from execution.event_category_copy_successor_20261206 import regular, manifest_entry
            _, source, rows = repair.history()
            links = [row[0] for row in rows if row[1:] == ['a3121c6c4733cc8317308ebaab1506a11dd9dd50', source]]
            assert len(links) == 1, 'unreviewed browser workspace helper'
            link = links[0]
            paths = set(git('diff','--no-renames','--name-only','-z',source,link).decode().split(chr(0)))
            assert paths == {n, 'execution/browser_ci_repair_successor_20261206.py',
                             'execution/tests/test_tablet_sync_successor_v1021.py', 'integrity_manifest.json', ''}
            assert regular(source,n)[0] == new[n]
            reviewed, pin = regular(link,n)
            assert manifest_entry(pin)['sha256'] == hashlib.sha256(reviewed).hexdigest()
            # Preserve the immutable full-history proof above. Accept only the
            # exact reviewed Tailscale successor, never arbitrary live edits.
            successor_base='792b0e8aae64787bee561ca617337232866d7610'
            successor='c3dcc46f263f562ceededa64188ff06f10f2c69f'
            successor_pin={'sha256':'301a6ed85e0a1fd91ad2b6573a9516739d10138e766edc6fcc1c8c5ba68503ff','bytes':6216}
            git('merge-base','--is-ancestor',candidate,successor_base)
            assert git('rev-list','--parents','-n','1',successor).decode().split()==[successor,successor_base]
            git('merge-base','--is-ancestor',successor,'HEAD')
            assert git('diff','--no-renames','--name-only','-z',successor_base,successor).decode().split('\0')==[n,'']
            assert checked(git('show',successor_base+':'+n),p)==new[n]
            tailscale = checked(git('show',successor+':'+n),successor_pin)
            # Both reviewed descendants made disjoint insertions in this helper.
            anchor = b"    if name == 'execution/tablet_workspace_verify_v1017.py':"
            assert new[n].count(anchor) == reviewed.count(anchor) == tailscale.count(anchor) == 1
            before, after = new[n].split(anchor)
            assert tailscale.startswith(before) and tailscale.endswith(anchor + after)
            addition = tailscale[len(before):-len(anchor + after)]
            assert reviewed.startswith(before + anchor)
            merged = before + addition + reviewed[len(before):]
            # The reviewed inventory hook follows the exact combined helper.
            photo_hook = 'd7e7ea5abd162d2640ea3c6ab017067f04f74317'
            git('merge-base','--is-ancestor',photo_hook,'HEAD')
            assert git('show',photo_hook+'^:'+n) == merged
            assert git('show',photo_hook+':'+n) == git('show','2962c3bf56e7e4260d7cb551dec27d2a665e101b:'+n)
            git('merge-base','--is-ancestor','2962c3bf56e7e4260d7cb551dec27d2a665e101b','HEAD')
            _verify_v63_workspace(n, raw)
            assert raw == git('show','HEAD:'+n)
            assert current[n] == {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        else:
            checked(raw,p)
            assert raw==new[n]==git('show','HEAD:'+n)
            assert current[n]==p
    return True


def preserve_history_checkout_scope(visible, source, head='HEAD', *, prior_head=None, repo=None):
    """Attribute only the exact full-history checkout to its older source."""
    name = '.github/workflows/repository-integrity-guard.yml'
    if repo is not None and Path(repo).resolve() != ROOT:
        return visible
    if head != 'HEAD' or name not in visible or len(visible) != len(set(visible)):
        return visible
    try:
        assert isinstance(source, str) and re.fullmatch(r'[0-9a-f]{40}', source)
        base = EXPECTED['base']
        git('merge-base', '--is-ancestor', source, base)
        pin = EXPECTED['before'][name]['sha256']
        assert hashlib.sha256(git('show', source + ':' + name)).hexdigest() == pin
        assert not git('diff', '--no-renames', '--name-only', source, base, '--', name)
        if prior_head and prior_head != 'HEAD':
            assert isinstance(prior_head, str) and re.fullmatch(r'[0-9a-f]{40}', prior_head)
            git('merge-base', '--is-ancestor', source, prior_head)
            git('merge-base', '--is-ancestor', prior_head, base)
            assert not git('diff', '--no-renames', '--name-only', source, prior_head, '--', name)
        assert validate_history_checkout(name, pin)
        return [path for path in visible if path != name]
    except (AssertionError, ImportError, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError):
        # Failed evidence keeps the original watched path and blocks release.
        return visible
