"""Exact follow-up for the photo summary snapshot; no device or approval claims."""
import json
from pathlib import Path

from execution.git_validation_cache import head_validation_request
from execution.registry_cycle_successor_20261128 import git, pinned
from execution.successor_git_reads_20261122 import immutable_source_evidence

ROOT = Path(__file__).resolve().parents[1]
PHOTO = "tablet_image_library_v1.js"
REGRESSION = "execution/tests/test_tablet_photo_cross_snapshot_20261206.py"
MANIFEST = "integrity_manifest.json"
V997_PHOTO = "411e410a35786a565501515886b32c66401af902"
SYNC_SOURCES = frozenset((
    "ba88782137041467190f252412c1a19858cadc66",  # V1003
    "e5875ab638db531dbc805fa2967c236840afdfe9",  # V1001
    "3aacfbeef3436837ac47b80f9785cd3898e3d67d",  # V1021
    "2d8039a46a92784ea1286ff22711836b0121746e",  # V999
    "6cd8c3da3d17bc8983b0467441380acd00ce0eb4",  # V1014
    "ebe077c18aee08b8466f4cd7f2b41216f3b3d813",  # V1034
    "cbf53671310d0181e2aa35667fe9d51ff2d33781",  # V1035
    "d31254c5ee1f82dcd14727bb94a6b1b53074ac00",  # V1036
    "f52be0e193c161f6e9d8fa44da27a23b85eff8b0",  # V1037
    "0389a135840e8ecb168716e11d81554f03a12d66",  # V1039
))
PROOF = json.loads(r'''{"baseline_commit":"ff0fb88ab486e4f878159f3a91865aff3818deca","candidate_commit":"f3647fdedd23376adb6548e1e6e9f421a214266e","baseline":{"tablet_image_library_v1.js":{"blob":"a41e014190a54ca8c1b7e44126e73ecd5e2929dc","sha256":"13e7b4bc3834ab9f26631af32316d2cec9724404125a38d4dbaabde33a711362","bytes":63315},"integrity_manifest.json":{"blob":"fdbb395a9c1f88adaf469a7b6608eaf973356c71","sha256":"f810a677f8f785a8962fbc06aeb5e63dc14b62a05d8a822a837e430998a133d0","bytes":329362}},"files":{"tablet_image_library_v1.js":{"blob":"075f8a43a081e9f1c1171f2a86c4d97f747910af","sha256":"d0a45230973a8e477669f3a53239bef07bf606776ee5c61661c3a8f996c5b2ee","bytes":63439},"execution/tests/test_tablet_photo_cross_snapshot_20261206.py":{"blob":"af581c65c55f9e3a6c3d86e3963d70a66468d785","sha256":"f113aed6c40e38e67a8a2e30f1189ec52a71426ae0b42522a872f65cd7d408e1","bytes":2359},"integrity_manifest.json":{"blob":"d35411318c900fecd93726e3dfb032a161d52ad5","sha256":"15e984ec1adced0ecfa833af1fa15e8f47248fb24c63e6d24cee3b5f4207ec0d","bytes":329543}}}''')

@head_validation_request()
def validate_photo_snapshot(*, source=V997_PHOTO, prior_digest=None):
    assert source == V997_PHOTO or source in SYNC_SOURCES, "unreviewed photo source"
    baseline, candidate = PROOF["baseline_commit"], PROOF["candidate_commit"]
    old_pin = PROOF["baseline"][PHOTO]
    if prior_digest is not None:
        assert prior_digest == old_pin["sha256"], PHOTO
    git("merge-base", "--is-ancestor", source, baseline)
    assert pinned(source, PHOTO, old_pin) == pinned(baseline, PHOTO, old_pin), PHOTO
    evidence = immutable_source_evidence(ROOT, PROOF, git, pinned)
    git("merge-base", "--is-ancestor", candidate, "HEAD")
    manifest = ROOT / MANIFEST
    assert manifest.is_file() and not manifest.is_symlink(), MANIFEST
    raw = manifest.read_bytes()
    assert raw == git("show", "HEAD:" + MANIFEST), MANIFEST
    live_pins, candidate_pins = json.loads(raw)["files"], json.loads(evidence[MANIFEST])["files"]
    for name in (PHOTO, REGRESSION):
        target = ROOT / name
        for part in (target, *target.parents):
            assert not part.is_symlink(), name
            if part == ROOT:
                break
        pin = PROOF["files"][name]
        assert target.read_bytes() == evidence[name] == pinned("HEAD", name, pin), name
        assert live_pins[name] == candidate_pins[name] == {
            "bytes": pin["bytes"], "sha256": pin["sha256"]}, name
    return True
