"""V1039 append-only source alignment; no deployment, training or CI approval."""
import copy
from datetime import datetime, timezone
import hashlib
import json
import unittest
from unittest.mock import patch
from execution.tests.test_tablet_sync_successor_v1035 import git, live, load, require, watched
from execution.tests.test_tablet_sync_successor_v1037 import (
    CANDIDATE as PREVIOUS, PINS as PREVIOUS_PINS, validate_v1037)
from execution.precollect_boundary_successor_20261129 import reviewed_precollect_paths

BASE = '7f5adbc25f9967207edace9fa314bc0a646e19f2'
CANDIDATE = '0389a135840e8ecb168716e11d81554f03a12d66'
FILES = ["TCG_CROSSCHECK/TABLET_GPT_TCG_GRADER_SYNC_CONTRACT_V1039.json","TCG_CROSSCHECK/TABLET_GPT/learning_snapshot_v1039_delta.json","TCG_CROSSCHECK/TCG_GRADER/tablet_gpt_learning_receipt_v1039.json","execution/tests/test_tablet_sync_successor_v1039.py"]
PRIOR = ["TCG_CROSSCHECK/TABLET_GPT_TCG_GRADER_SYNC_CONTRACT_V1037.json","TCG_CROSSCHECK/TABLET_GPT/learning_snapshot_v1037_delta.json","TCG_CROSSCHECK/TCG_GRADER/tablet_gpt_learning_receipt_v1037.json"]
PINS = {".github/workflows/gpt-tcg-drive-package.yml":{"blob":"e9b5c4271f2dfa987e6eb3e69e2fa1d2bd54320c","sha256":"1e0f7daefb58ca8bb11c145b92613361da55dcf40d3bf010bc879bc3e3a32510","bytes":12547},"execution/tablet_menu_shell_v903.js":{"blob":"8fd9cc86b730aae7ebf31987c661d7441a8f4ee7","sha256":"88984e8b3fb44ed48d3cc3f17bc23a03d5262ba0d4856dd7423196684d47ec99","bytes":25291},"execution/tablet_menu_shell_v903.py":{"blob":"ee2e4168aeb468ceaa6c4d33d7b4b428bf90f03f","sha256":"2cdd02b0acf1dfc0c0381acf3de7fcb811f71b435b9a0c34adb1f5625bbc2424","bytes":31154},"execution/tablet_workspace_verify_v1017.py":{"blob":"debce0b7c25c1de2fe642ccca0324b53d2eeb600","sha256":"78cbba73d1eb3f25378ff3c39a551dafadf28cfbbbb24f6e0a33118510dae274","bytes":7787},"execution/tests/test_video_ui_successor_v881.py":{"blob":"8aeaf93e3c36a7d471800c6a79746a59fe3991ff","sha256":"0e0e120220b65192cbe1f99d8dd54458d5aecc800c62f4efd815f3288b87e9a3","bytes":5611},"tcg_updater.py":{"blob":"3006314e744bbf89a0c1192ce31d10194eea55f7","sha256":"c6a50bbdaa1ac6c3aecf2138c6a13071ec4e7e042ca5d3e85966e57dea571e52","bytes":119593}}
META = {"TCG_CROSSCHECK/TABLET_GPT_TCG_GRADER_SYNC_CONTRACT_V1039.json":"9a51b2a514083558c4a32c7770ac91661d021d40ce3a584cfed419f00f7126ed","TCG_CROSSCHECK/TABLET_GPT/learning_snapshot_v1039_delta.json":"0b3f03a36e9eb5d09c63c4dd2f15bd1cf375f049d0b8c014d0da951b0e507105","TCG_CROSSCHECK/TCG_GRADER/tablet_gpt_learning_receipt_v1039.json":"5bdd601a05b5e460cca8ccaef00be379a39e373837027c9f4060434500444d57"}
PRIOR_META = {"TCG_CROSSCHECK/TABLET_GPT_TCG_GRADER_SYNC_CONTRACT_V1037.json":"9298aa51c17d378a156b11d43b62992633f6aa119586fd800cbe8b6d0d5c2ad8","TCG_CROSSCHECK/TABLET_GPT/learning_snapshot_v1037_delta.json":"cf7e8f14421ee3c7453a3d9774f01216258280667343502f6448ddf67a0d4082","TCG_CROSSCHECK/TCG_GRADER/tablet_gpt_learning_receipt_v1037.json":"03d10745ba0e584cdd85c3dcee70e5187af343ac17ffe11e456be9a326436676"}
TRANSITION = ["execution/tests/test_video_ui_successor_v881.py","tcg_updater.py"]

def reviewed_v1039_repository_cutover(paths):
    """Delegate only the exact repository migration, retaining historical pins."""
    from execution import tablet_tool_recovery_successor_20261127 as proof
    scheduler = 'TABLET_SCHEDULED_UPDATE.sh'
    workflow = '.github/workflows/gpt-tcg-drive-package.yml'
    relevant = set(paths) & {scheduler, workflow}
    if not relevant:
        return set()
    require(len(paths) == len(set(paths)), 'duplicate cutover evidence')
    raw_manifest = live('integrity_manifest.json')
    require(raw_manifest == git('show', 'HEAD:integrity_manifest.json'), 'uncommitted cutover manifest')
    pins = json.loads(raw_manifest)['files']
    if scheduler in relevant:
        proof.validate_scheduler_cutover(CANDIDATE)
        current = live(scheduler)
        require(pins[scheduler] == {'sha256': hashlib.sha256(current).hexdigest(), 'bytes': len(current)}, 'scheduler manifest')
    if workflow in relevant:
        require(PINS[workflow] == proof.EXPECTED['files'][workflow], 'workflow historical pin')
        proof.pinned(CANDIDATE, workflow, PINS[workflow])
        require(proof.validate_tablet_tool_recovery(workflow, proof.EXPECTED['baseline'][workflow]['sha256']), 'workflow cutover proof')
    return relevant


def validate_v1039():
    prior, old_delta, old_receipt = (load(n, PRIOR_META[n]) for n in PRIOR)
    c, d, r = (load(n, META[n]) for n in FILES[:3])
    for n in PRIOR:
        require(live(n) == git('show', CANDIDATE + ':' + n), 'prior metadata: ' + n)
    manifest_raw = live('integrity_manifest.json')
    require(manifest_raw == git('show', 'HEAD:integrity_manifest.json'), 'uncommitted manifest')
    manifest = json.loads(manifest_raw)['files']
    for n in FILES + PRIOR:
        raw = live(n)
        require(raw == git('show', 'HEAD:' + n), 'uncommitted metadata: ' + n)
        require(manifest[n] == {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}, 'manifest: ' + n)
    require(c['prior_contract'] == PRIOR[0] and c['prior_delta_snapshot'] == PRIOR[1], 'prior lineage')
    require([c['delta_snapshot'], c['receiver_receipt'], c['verification_test']] == FILES[1:], 'generation paths')
    for k in ('schema_version', 'rules', 'share_policy', 'current_required_merge_prs'):
        require(c[k] == prior[k], 'policy: ' + k)
    w = copy.deepcopy(prior['freshness_watch'])
    w['exclude_paths'] = sorted(set(w['exclude_paths']) | set(FILES))
    require(c['freshness_watch'] == w, 'watch policy drift')
    require(c['prior_required_lesson_count'] == prior['current_required_lesson_count']
            and c['delta_required_lesson_count'] == len(d['lessons']) == 1
            and c['current_required_lesson_count'] == c['prior_required_lesson_count'] + 1, 'lesson counts')
    q = c['candidate_sync']
    require(q['base_main_sha'] == d['source_main_sha'] == r['source_main_sha'] == BASE, 'base')
    require(q['candidate_commit'] == q['functional_candidate_commit'] == CANDIDATE
            and q['candidate_commit_kind'] == 'v1039_repository_only_exact_precollect_successor', 'candidate')
    require(q['generation_files'] == FILES and q['watched_paths'] == sorted(PINS), 'scope')
    require(q['requires_exact_watched_path_match'] is True and q['post_merge_coverage_allowed'] is True, 'scope flags')
    for k, f in (('reviewed_blobs', 'blob'), ('reviewed_sha256', 'sha256'), ('reviewed_bytes', 'bytes')):
        require(q[k] == {n: pin[f] for n, pin in PINS.items()}, 'pin: ' + k)
    digest = hashlib.sha256(json.dumps(d['lessons'], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(d['prior_delta'] == PRIOR[1] and d['prior_lesson_digest_sha256'] == r['prior_lesson_digest_sha256']
            == old_delta['lesson_digest_sha256'], 'prior digest')
    require(digest == d['lesson_digest_sha256'] == r['delta_lesson_digest_sha256'], 'lesson digest')
    require(r['accepted_lesson_ids'] == [x['lesson_id'] for x in d['lessons']]
            and r['source_snapshots'] == [FILES[1]], 'receipt lessons')
    require(d['covered_merges'] == [] and d['share_policy'] == old_delta['share_policy']
            and r['alignment_policy'] == old_receipt['alignment_policy'], 'merge or policy drift')
    v = r['verification']
    require(r['status'] == 'SYNCED_VERIFIED' and v['verified_result'] == 'TABLET_GPT_TCG_GRADER_MATCH'
            and v['contract_version'] == 'v1039' and v['verification_test'] == FILES[3]
            and v['verification_mode'] == 'repository_only_exact_precollect_successor', 'receipt metadata')
    require(v['device_reverification_required'] is True, 'device recheck')
    for k in ('source_code_and_fixture_review_verified', 'physical_tablet_runtime_verified',
              'physical_drive_readback_verified', 'model_training_authorized',
              'raw_grading_calibration_modified', 'main_merge_authorized'):
        require(v[k] is False, 'false approval: ' + k)
    for value in (d['built_at'], r['received_at']):
        t = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(t.tzinfo is not None and t.timestamp() <= datetime.now(timezone.utc).timestamp() + 180, 'future timestamp')
    for a, z in ((BASE, CANDIDATE), (PREVIOUS, CANDIDATE), (CANDIDATE, 'HEAD')):
        git('merge-base', '--is-ancestor', a, z)
    require(watched(c, BASE, CANDIDATE) == sorted(PINS), 'exact cumulative scope')
    require(watched(c, PREVIOUS, CANDIDATE) == TRANSITION, 'exact prior transition')
    post = watched(c, CANDIDATE, 'HEAD')
    from execution.photo_link_outcomes_successor_20261206 import reviewed_photo_paths
    exact_photos = reviewed_photo_paths(post, source=CANDIDATE)
    post = [path for path in post if path not in exact_photos]
    require(len(post) == len(set(post)), 'duplicate watched evidence')
    from execution.tablet_feature_review_successor_20261203 import reviewed_feature_paths
    exact_features = reviewed_feature_paths(post, source=CANDIDATE)
    post = [name for name in post if name not in exact_features]
    from execution.events_collection_successor_20261123 import reviewed_promo_date_paths
    exact_promo = reviewed_promo_date_paths(post, source=CANDIDATE, reader=git, current=live)
    from execution.feature_fix_successor_20261205 import reviewed_fix_paths
    exact_fix = set(reviewed_fix_paths(post, source=CANDIDATE, reader=git))
    exact_cutover = reviewed_v1039_repository_cutover(post)
    require([name for name in post if name not in exact_promo | exact_fix | exact_cutover] == [], 'unreviewed watched change')
    require(validate_v1037() == sorted(PREVIOUS_PINS), 'previous source proof')
    require(reviewed_precollect_paths(TRANSITION, source=PREVIOUS) == set(TRANSITION), 'precollect proof')
    for n, pin in PINS.items():
        raw = git('show', CANDIDATE + ':' + n)
        entry = ('100644 blob ' + pin['blob'] + '\t' + n + '\0').encode()
        require(git('ls-tree', '-z', CANDIDATE, '--', n) == entry, 'historical tree: ' + n)
        require(hashlib.sha256(raw).hexdigest() == pin['sha256'] and len(raw) == pin['bytes'], 'digest: ' + n)
        if n in exact_cutover:
            require(reviewed_v1039_repository_cutover([n]) == {n}, 'cutover source proof: ' + n)
        else:
            require(git('ls-tree', '-z', 'HEAD', '--', n) == entry, 'tree: ' + n)
            require(live(n) == raw == git('show', 'HEAD:' + n), 'source: ' + n)
            require(manifest[n] == {'sha256': pin['sha256'], 'bytes': pin['bytes']}, 'source manifest: ' + n)
    return sorted(PINS)

def assert_latest_reviewed_scope(testcase, version, candidate_commit, post):
    """Keep legacy scopes strict, accepting only separately pinned V1039 descendants."""
    if post and version == 1039:
        testcase.assertEqual(CANDIDATE, candidate_commit)
        testcase.assertEqual(len(post), len(set(post)), "duplicate watched evidence")
        from execution.tablet_feature_review_successor_20261203 import reviewed_feature_paths
        exact_features = reviewed_feature_paths(post, source=CANDIDATE)
        remaining = [name for name in post if name not in exact_features]
        from execution.feature_fix_successor_20261205 import reviewed_fix_paths
        exact_fix = set(reviewed_fix_paths(remaining, source=CANDIDATE, reader=git))
        remaining = [name for name in remaining if name not in exact_fix]
        from execution.events_collection_successor_20261123 import reviewed_promo_date_paths
        from execution.photo_link_outcomes_successor_20261206 import reviewed_photo_paths
        exact_event = reviewed_promo_date_paths(
            [name for name in remaining if name in {"execution/tablet_event_summary_v890.py",
                                                       "verify_browser_runtime.js"}],
            source=CANDIDATE, reader=git, current=live)
        exact_photo = reviewed_photo_paths(remaining, source=CANDIDATE)
        remaining = [name for name in remaining if name not in exact_event | exact_photo]
        exact_cutover = reviewed_v1039_repository_cutover(remaining)
        remaining = [name for name in remaining if name not in exact_cutover]
        testcase.assertIn(remaining, ([], ["update_promo_events.py"]))
        testcase.assertEqual(sorted(PINS), validate_v1039())
    else:
        testcase.assertEqual([], post, "latest successor has uncovered watched changes")


class TabletSyncV1039Tests(unittest.TestCase):
    def test_legacy_scope_bridge(self):
        with patch(__name__ + '.validate_v1039', return_value=sorted(PINS)) as proof:
            assert_latest_reviewed_scope(self, 1039, CANDIDATE, [])
            proof.assert_not_called()
            assert_latest_reviewed_scope(self, 1039, CANDIDATE, ['update_promo_events.py'])
            proof.assert_called_once_with()
            for version, commit, paths in (
                    (1038, CANDIDATE, ['update_promo_events.py']),
                    (1039, '0'*40, ['update_promo_events.py']),
                    (1039, CANDIDATE, ['unknown.py']),
                    (1039, CANDIDATE, ['update_promo_events.py', 'unknown.py']),
                    (1039, CANDIDATE, ['update_promo_events.py']*2)):
                with self.subTest(version=version, paths=paths), self.assertRaises(AssertionError):
                    assert_latest_reviewed_scope(self, version, commit, paths)
            proof.assert_called_once_with()

    def test_repository_cutover_only_exact_known_paths(self):
        scheduler = 'TABLET_SCHEDULED_UPDATE.sh'
        workflow = '.github/workflows/gpt-tcg-drive-package.yml'
        self.assertEqual(reviewed_v1039_repository_cutover([scheduler, workflow, 'unknown.py']), {scheduler, workflow})
        self.assertEqual(reviewed_v1039_repository_cutover(['unknown.py']), set())
        with self.assertRaises(AssertionError):
            reviewed_v1039_repository_cutover([scheduler, scheduler])
        # No unrelated paths become approved by the cutover bridge.
        with patch(__name__ + '.validate_v1039', return_value=sorted(PINS)):
            with self.assertRaises(AssertionError):
                assert_latest_reviewed_scope(self, 1039, CANDIDATE, [scheduler, 'unknown.py'])

    def test_repository_cutover_rejects_live_drift_and_wrong_manifest(self):
        from execution import tablet_tool_recovery_successor_20261127 as proof
        scheduler = 'TABLET_SCHEDULED_UPDATE.sh'
        workflow = '.github/workflows/gpt-tcg-drive-package.yml'
        original = proof.live_bytes
        for path in (scheduler, workflow):
            with self.subTest(path=path), patch.object(proof, 'live_bytes', side_effect=lambda n: original(n) + (b'x' if n == path else b'')):
                with self.assertRaises(AssertionError):
                    reviewed_v1039_repository_cutover([path])
        current = live
        with patch(__name__ + '.live', side_effect=lambda n: current(n) + (b' ' if n == 'integrity_manifest.json' else b'')):
            with self.assertRaises(AssertionError):
                reviewed_v1039_repository_cutover([scheduler])

    def test_legacy_scope_bridge_rejects_failed_proof(self):
        for failure in ([], ['unknown.py']):
            with patch(__name__ + '.validate_v1039', return_value=failure), self.assertRaises(AssertionError):
                assert_latest_reviewed_scope(self, 1039, CANDIDATE, ['update_promo_events.py'])
        with patch(__name__ + '.validate_v1039', side_effect=AssertionError('proof failed')), self.assertRaises(AssertionError):
            assert_latest_reviewed_scope(self, 1039, CANDIDATE, ['update_promo_events.py'])

    def test_exact(self):
        self.assertEqual(sorted(PINS), validate_v1039())

    def test_extra_watched_change_rejected(self):
        original = watched
        with patch(__name__ + '.watched', side_effect=lambda c,a,b: original(c,a,b)
                   + (['unknown_runtime.py'] if a == CANDIDATE and b == 'HEAD' else [])):
            with self.assertRaises(AssertionError):
                validate_v1039()

    def test_current_source_mutation_rejected(self):
        original = live
        with patch(__name__ + '.live', side_effect=lambda n: original(n) + (b'x' if n == 'tcg_updater.py' else b'')):
            with self.assertRaises(AssertionError):
                validate_v1039()

    def test_metadata_mutation_rejected(self):
        original = live
        for name in (FILES[0], PRIOR[0], 'integrity_manifest.json'):
            with self.subTest(name=name), patch(__name__ + '.live', side_effect=lambda n: original(n) + (b' ' if n == name else b'')):
                with self.assertRaises(AssertionError):
                    validate_v1039()

    def test_false_approval_rejected(self):
        original = load
        def changed(n, digest):
            obj = original(n, digest)
            if n == FILES[2]:
                obj['verification']['main_merge_authorized'] = True
            return obj
        with patch(__name__ + '.load', changed), self.assertRaises(AssertionError):
            validate_v1039()

if __name__ == '__main__':
    unittest.main()
