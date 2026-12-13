"""Exact source successor for the six video-review repairs; no device approval."""
from pathlib import Path
import hashlib
import json
import subprocess

from execution.event_validation_reads_20261123 import live_request, read_live
from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read as read_git

ROOT = Path(__file__).resolve().parents[1]
PROOF_PATH = ".github/tablet-autonomy/tablet_feature_review_20261203.json"
EXPECTED = {'schema': 'tcg-tablet-feature-review/20261203',
 'baseline_commit': '5c52d4331e1fd3fdec8965b8cbbd4b9028ba6ef6',
 'candidate_commit': '5b6a6262f3fa48971d912d6640843b6e79dc9374',
 'baseline': {'auto_validation_flow.js': {'blob': '3dd30949426de4c0c4db690612339c6d13d13285',
                                          'sha256': '264280b17ce3306b92e3a46821d05d18f9f92b2757c84924222119601b32aa81',
                                          'bytes': 4723},
              'box_knowledge_stats.js': {'blob': '9a89830787ac71331b8184f5fd595c72097deda2',
                                         'sha256': 'bb20e7e21329b3e5cdebca3ecbdaa96477ac030a38eda37d94219950f8911583',
                                         'bytes': 32690},
              'execution/tablet_event_labels_20261122.py': {'blob': '6bdb5cdd3bd99db2ff4e4aa55c744157a7fe78a0',
                                                            'sha256': 'fa6cd2a90a960f828d9d4066b2b124d22798954f1b14116335292450a60daf01',
                                                            'bytes': 1800},
              'execution/tests/test_hot_evidence_v1019.py': {'blob': 'f3af50eefe782252f9787cc474bbdb4197d8455f',
                                                             'sha256': 'b85e38d4f1f76336073c9d821deea20465dcd02e4c0197aa9ca9bb5af96200b4',
                                                             'bytes': 6950},
              'execution/tests/test_tablet_event_labels_20261122.py': {'blob': '7d2a0115b5553e64e3bba5a56bd2552d6355f819',
                                                                       'sha256': 'ad527522e14b11a01d1dc14058e532e1ed71038ceb9409f75a1674f0e3467936',
                                                                       'bytes': 3409},
              'execution/tests/test_video_economics_v997.py': {'blob': '0a5e23105fcdc35ca5ec66d1cc7abd740a23b611',
                                                               'sha256': '6b17c302a18b3bbad50fd3910115141da5f74030a892e9ee5025882814a28508',
                                                               'bytes': 3308},
              'grade_learning_guard_v135.js': {'blob': '27ec8c412b6d366ef35c87f136c5de14148a263a',
                                               'sha256': '055fd6f431b9be7352a60468036d9a057e980f641fb8f9890cc4fbf240511ecf',
                                               'bytes': 16149},
              'index.html': {'blob': '6606529d233ec3952ed7e57d403a6fc128dfaa8b',
                             'sha256': '3fd90dc27a100060132cbffd265ae53c2b901c0c0f662c4315195c6ee2f19175',
                             'bytes': 352120},
              'integrity_manifest.json': {'blob': '1e4ee0d5d862c609584dbeb5bd1b908455a9c046',
                                          'sha256': 'd1c7e36697fe9dd23432bf6035d65a9b441401a6aa5479e7c3be455719732b6f',
                                          'bytes': 327103},
              'test_grading_hierarchy_v17.py': {'blob': '99ef5aa19dcfa4f4ad912b35902e255d6cbb5a70',
                                                'sha256': '33681fad26df4df78a6864fe4502204e982d46c998896928e7c17a292efb5875',
                                                'bytes': 5269}},
 'files': {'auto_validation_flow.js': {'blob': 'b3ccb141de345821f3a7f7891befbc530bf5229e',
                                       'sha256': 'edaa0e8640c60e5dd7ae914aa378bf588c8ea15126da086e9fb31799da52eb23',
                                       'bytes': 5222},
           'box_knowledge_stats.js': {'blob': '194bd77a87cf15fa2b8cbe57208c417735adbeae',
                                      'sha256': '56e214126ffb93273cc9096babb431f15cbe8a9fb9433ddf9029fc803c830124',
                                      'bytes': 33727},
           'execution/tablet_event_labels_20261122.py': {'blob': '44f43b0caacc1239e22df07dcb64f17b1a87fe20',
                                                         'sha256': 'a868ecc68f68b6db897bb0384d5447a5e93f3b4a863998fea5bcf59fac81e226',
                                                         'bytes': 1915},
           'execution/tests/test_hot_evidence_v1019.py': {'blob': 'b42d64f6c53de4b59364d3d9347a9618483768ac',
                                                          'sha256': 'eda95161e0b0f7e2b0234b1cd0552407d9d7d23b2b6669b06e65e2ca929d1079',
                                                          'bytes': 10766},
           'execution/tests/test_tablet_event_labels_20261122.py': {'blob': 'c50c3c8356aad4b2a6b497f1468615bdb918983d',
                                                                    'sha256': '047fc60fa8b1209e8d27b8a2577a8e4cc2c08d294619c6f5ba1d646dfc93b4f0',
                                                                    'bytes': 5207},
           'execution/tests/test_video_economics_v997.py': {'blob': 'c29878629966c7992547b83873a82be0551b37f7',
                                                            'sha256': '0d32de7c478d5d0a876a68c6316486d0b4a1ba48121d8869baa64b34c1820687',
                                                            'bytes': 4731},
           'grade_learning_guard_v135.js': {'blob': 'a76b05b1803e5f2f19e9342a565d6a0b7e18bba4',
                                            'sha256': '9ffdecaba2d98714723169b4dfc2b69d60978a315b04f1c782c8ff1757932a27',
                                            'bytes': 16980},
           'index.html': {'blob': 'abd27e001ceb3c49780e565c239bb87822699690',
                          'sha256': 'be52b3ffa38f160230dda3b936eca7d5f605c683d93e1f228cee8154d408d393',
                          'bytes': 352956},
           'integrity_manifest.json': {'blob': '8d2f73e7eb535763474215bc2776cccdedf35cc1',
                                       'sha256': '7d56a7dc2332d77fc8aca7b7bcf9e244cc3bf3cdfa6d5261514cd2c533a15f18',
                                       'bytes': 327105},
           'test_grading_hierarchy_v17.py': {'blob': 'f23feb319e881607e961d5920d70082dd3e9fc3b',
                                             'sha256': '782cfdb919ccc091dc7660d97c1b812a4cb1bf802ec6755a3815d6a613aedcf8',
                                             'bytes': 13368}},
 'physical_tablet_verified': False,
 'deployment_allowed': False,
 'runtime_data_modified': False,
 'model_training_authorized': False,
 'followups': [{'baseline_commit': 'ea39a8b3ba59547f6eba092d9f5597b5ac75d483',
                'candidate_commit': '9ac641b30e8383e416d56f8163b5ca3881ac246b',
                'baseline': {'auto_validation_flow.js': {'blob': 'b3ccb141de345821f3a7f7891befbc530bf5229e',
                                                         'sha256': 'edaa0e8640c60e5dd7ae914aa378bf588c8ea15126da086e9fb31799da52eb23',
                                                         'bytes': 5222},
                             'index.html': {'blob': 'abd27e001ceb3c49780e565c239bb87822699690',
                                            'sha256': 'be52b3ffa38f160230dda3b936eca7d5f605c683d93e1f228cee8154d408d393',
                                            'bytes': 352956},
                             'integrity_manifest.json': {'blob': 'dfce162d1190d32e11af5614b6834b5eb95fc49f',
                                                         'sha256': '0cd4d2ea6aa9b3779b543c914ca5766aefaa961572d5d391a887b4d927eeb76c',
                                                         'bytes': 327466},
                             'test_grading_hierarchy_v17.py': {'blob': 'f23feb319e881607e961d5920d70082dd3e9fc3b',
                                                               'sha256': '782cfdb919ccc091dc7660d97c1b812a4cb1bf802ec6755a3815d6a613aedcf8',
                                                               'bytes': 13368}},
                'files': {'auto_validation_flow.js': {'blob': '79c7eec3c55ebbc01be3c4edd18f9d1e75ff333b',
                                                      'sha256': 'd5638748bf7c44e0f1ce899d2b52efffee4361ddd3950910591e47c43fa92e5e',
                                                      'bytes': 5516},
                          'index.html': {'blob': '3d259b7f90e459e8583ac4fd218c8b166bbabe47',
                                         'sha256': '6f4b6b80cf454a8da6463047ecb3fb338c54b2cda74fb6cca8bdb2ed1d3d7d31',
                                         'bytes': 352898},
                          'integrity_manifest.json': {'blob': 'b9834bbc5fbe48745d166940723b648bd7ed1dc6',
                                                      'sha256': '3285c5517ab5bc2fda0a3dfcfd4c69a2af87e84c572c13f09eac89a48ca0ed52',
                                                      'bytes': 327466},
                          'test_grading_hierarchy_v17.py': {'blob': '38f54841e5f28a0b3a637c206329a57fe16bd4c0',
                                                            'sha256': '3e0d7e7ad28d7ca757d65d0ebb6dd85970a280e08697e6966193ba6531a6aa6b',
                                                            'bytes': 16026}}},
               {'baseline_commit': '1dc441d9433eb09739c0bfabdf1ae738515ffd6a',
                'candidate_commit': '61de98bc1e4a36d4d6a881db220d9f446469c5fb',
                'baseline': {'integrity_manifest.json': {'blob': 'fc75f38ed1f7235406fd6a0f4a0dbb4948e358d5',
                                                         'sha256': '5a5e30593295790b9267e2dfd616f23466b4701b4d1ce379cec19669574728c3',
                                                         'bytes': 327467},
                             'test_grading_hierarchy_v17.py': {'blob': '38f54841e5f28a0b3a637c206329a57fe16bd4c0',
                                                               'sha256': '3e0d7e7ad28d7ca757d65d0ebb6dd85970a280e08697e6966193ba6531a6aa6b',
                                                               'bytes': 16026}},
                'files': {'integrity_manifest.json': {'blob': 'ae8933729e40edd215e9771a0ed0dc54423ddc4d',
                                                      'sha256': 'e1c3ed3d2fb81cdcb162f9fc0580b78000506f6d5de70dde928f484dc77556d9',
                                                      'bytes': 327467},
                          'test_grading_hierarchy_v17.py': {'blob': '1967e078ef93cfd01cc3b063a264acb8508832da',
                                                            'sha256': '9bd0bab6aee5a0482d37f4c2407414761552f196a222841f1284b6d3f02551e9',
                                                            'bytes': 16195}}}]}


def git(*args):
    # Historical evidence must not be replaced by local replacement objects.
    return read_git(ROOT, "--no-replace-objects", *args)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate proof key")
        result[key] = value
    return result


def load(raw):
    return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=unique_object)


def pin_bytes(raw, pin):
    assert len(raw) == pin["bytes"] and hashlib.sha256(raw).hexdigest() == pin["sha256"], "review bytes changed"
    assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == pin["blob"], "review blob changed"
    return raw


def pinned(ref, name, pin):
    assert git("ls-tree", "-z", ref, "--", name) == ("100644 blob " + pin["blob"] + "\t" + name + "\0").encode(), "review file mode changed"
    return pin_bytes(git("show", ref + ":" + name), pin)


def regular_file(name):
    parts = name.split("/")
    assert all(part not in ("", ".", "..") for part in parts), "unsafe feature path"
    target = ROOT
    for part in parts:
        target = target / part
        assert not target.is_symlink(), "feature path has a linked component"
    assert target.is_file(), "feature path missing"
    return target


def live(name, reviewed):
    target = regular_file(name)
    raw = read_live(target)
    assert raw == reviewed == git("show", "HEAD:" + name), "unreviewed review descendant"
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert git("ls-tree", "-z", "HEAD", "--", name) == ("100644 blob " + blob + "\t" + name + "\0").encode()
    return raw


def reviewed_step(step):
    base, candidate = step["baseline_commit"], step["candidate_commit"]
    parents = [line[7:] for line in git("cat-file", "-p", candidate).decode().split("\n\n", 1)[0].splitlines() if line.startswith("parent ")]
    assert parents == [base], "wrong feature candidate parent"
    git("merge-base", "--is-ancestor", candidate, "HEAD")
    changed = git("diff", "--no-renames", "--name-only", "-z", base, candidate).decode().split("\0")
    assert changed == sorted(step["files"]) + [""], "unexpected feature candidate scope"
    assert set(step["baseline"]) == set(step["files"]), "feature baseline scope changed"
    before = {path: pinned(base, path, pin) for path, pin in step["baseline"].items()}
    reviewed = {path: pinned(candidate, path, pin) for path, pin in step["files"].items()}
    old_manifest, new_manifest = load(before["integrity_manifest.json"]), load(reviewed["integrity_manifest.json"])
    assert {k: v for k, v in old_manifest.items() if k != "files"} == {k: v for k, v in new_manifest.items() if k != "files"}, "feature manifest policy changed"
    expected_changed = set(step["files"]) - {"integrity_manifest.json"}
    old_files, new_files = old_manifest["files"], new_manifest["files"]
    actual_changed = {path for path in set(old_files) | set(new_files) if old_files.get(path) != new_files.get(path)}
    assert actual_changed == expected_changed, "feature manifest scope changed"
    for path in expected_changed:
        assert old_files[path] == {key: step["baseline"][path][key] for key in ("sha256", "bytes")}
        assert new_files[path] == {key: step["files"][path][key] for key in ("sha256", "bytes")}
    return reviewed


@head_validation_request()
@live_request
def validate_feature_review(name, prior_digest=None):
    e = EXPECTED
    assert name in e["baseline"] and name != "integrity_manifest.json", "unreviewed feature path"
    assert prior_digest in (None, e["baseline"][name]["sha256"]), "wrong feature prior digest"
    assert e["physical_tablet_verified"] is False and e["deployment_allowed"] is False
    assert e["runtime_data_modified"] is False and e["model_training_authorized"] is False
    proof = regular_file(PROOF_PATH)
    assert load(read_live(proof)) == e, "feature proof changed"
    live(PROOF_PATH, read_live(proof))
    reviewed = reviewed_step(e)
    final_pins = dict(e["files"])
    previous = e["candidate_commit"]
    for followup in e.get("followups", []):
        assert set(followup["files"]) <= set(e["files"]), "unreviewed followup path"
        git("merge-base", "--is-ancestor", previous, followup["baseline_commit"])
        # Proof-only commits may intervene; none can smuggle a source change
        # into a later candidate's baseline or erase the original repair pins.
        for path, pin in final_pins.items():
            if path != "integrity_manifest.json":
                assert pinned(followup["baseline_commit"], path, pin) == reviewed[path]
        reviewed.update(reviewed_step(followup))
        final_pins.update(followup["files"])
        previous = followup["candidate_commit"]
    current = regular_file("integrity_manifest.json")
    current_raw = read_live(current)
    assert current_raw == git("show", "HEAD:integrity_manifest.json"), "uncommitted feature manifest"
    current_files = load(current_raw)["files"]
    for path in sorted(set(final_pins) - {"integrity_manifest.json"}):
        expected_pin = {key: final_pins[path][key] for key in ("sha256", "bytes")}
        if path == "box_knowledge_stats.js" and current_files[path] != expected_pin:
            # Keep the last exact 12/03 predecessor pinned. Only the separately
            # attested game-qualified BOX trading repair may replace its bytes.
            from execution.feature_fix_successor_20261205 import reviewed_fix_paths
            assert pinned(previous, path, final_pins[path]) == reviewed[path]
            assert reviewed_fix_paths([path], source=previous) == [path], "unreviewed BOX descendant"
            continue
        if path in {"index.html", "execution/tests/test_video_economics_v997.py"} and current_files[path] != expected_pin:
            from execution import tablet_audit_successor_20261206 as audit
            # Never use the production checkout's evidence for another repository.
            assert ROOT.resolve() == audit.prior.ROOT.resolve(), "feature manifest pin changed in another checkout"
            assert pinned(previous, path, final_pins[path]) == reviewed[path]
            assert audit.validate_audit_descendant(path, reviewed[path])
            continue
        assert current_files[path] == expected_pin, "feature manifest pin changed"
        live(path, reviewed[path])
    from execution.csp_validation_cache import assert_csp_bytes
    assert assert_csp_bytes(reviewed["index.html"])
    return True


def reviewed_feature_paths(visible, source, head="HEAD"):
    """Account only for this exact delta, retaining every earlier source change."""
    try:
        paths = list(visible)
        if head != "HEAD" or len(paths) != len(set(paths)):
            return set()
        candidates = set(paths) & (set(EXPECTED["baseline"]) - {"integrity_manifest.json"})
        if not candidates:
            return set()
        base = EXPECTED["baseline_commit"]
        git("merge-base", "--is-ancestor", source, base)
        result = {name for name in candidates
                  if not git("diff", "--no-renames", "--name-only", "-z", source, base, "--", name)}
        if result:
            name = sorted(result)[0]
            assert validate_feature_review(name, prior_digest=EXPECTED["baseline"][name]["sha256"])
        return result
    except (AssertionError, KeyError, OSError, TypeError, ValueError, UnicodeError, subprocess.SubprocessError):
        return set()
