"""Exact source review for the existing registry/collection ordering repair."""
import hashlib,json
from pathlib import Path
from execution.git_validation_cache import head_validation_request
from execution.event_validation_reads_20261123 import live_request, read_live
from execution.successor_git_reads_20261122 import read, immutable_source_evidence
ROOT=Path(__file__).resolve().parents[1]
EXPECTED=json.loads(r'''{"baseline_commit": "0f37a466e6b57aa68c600159eb733aea081c7471", "candidate_commit": "9887b8387c002e33cfe87b93d341d55213c8d8c0", "baseline": {"auto_update_all.py": {"blob": "97c710bc13987f55a179954f596c39b3972f075a", "sha256": "0c294e1bb1d41c51448f6e0b94fb2f33f6dff1866ae7eea4ed440d165abe8ba7", "bytes": 79767}}, "files": {"auto_update_all.py": {"blob": "8fcf51686dde7ec05fe23329fdb4ebdccdbe5a62", "sha256": "d99eb90a5b617d6eb0e8eca0c144c0d53be320c525cf22d363faddb4b3148da1", "bytes": 80176}, "execution/tests/test_registry_cycle_boundary_20261128.py": {"blob": "0d58961619d401b8e3c0c62e51072265cec02ff3", "sha256": "4f410a4f187e8f65b78d779b5cc6839e43c556ae7c64a219688b9e14eac189ee", "bytes": 2889}, "integrity_manifest.json": {"blob": "e95bd141bf569f4f2aa64585925607d7a7c32d7f", "sha256": "8d5fa35a43fb8f121b252c4971928b682cdee9107ba4a0b8f685e7d83ff602ba", "bytes": 324110}, "test_grading_self_learning.py": {"blob": "b1700ba66756fbd4dc5e4f281122a2f6fb50e8b7", "sha256": "ac3c9cd257b72fe15cf8d2bb18b55ddf93efae624d6c6caae08a336e18cac6a5", "bytes": 10262}}}''')
# Separate exact descendant; the original registry-cycle pins above stay immutable.
AUX_EXPECTED=json.loads(r'''{"baseline_commit":"f3050d991eb3d358200dac7473f344ae9ae9b242","candidate_commit":"ce600810b95371118a1b0b011ea8b86f86434a66","baseline":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"814b33535f9a7996f30d19849753c4405e302f54","sha256":"1c7fe216c22376b58ab5528b83e8ca7b196f9b15ad810a87830cf78b8c48a1d1","bytes":24778},"auto_update_all.py":{"blob":"8fcf51686dde7ec05fe23329fdb4ebdccdbe5a62","sha256":"d99eb90a5b617d6eb0e8eca0c144c0d53be320c525cf22d363faddb4b3148da1","bytes":80176},"integrity_manifest.json":{"blob":"c45de2385dff78ef5eac227db2ef4d0759478a01","sha256":"31b53166c0a113d100de511165c07bb3d6cad9f37b208e40dddc3c27c540eb5f","bytes":326408},"test_auxiliary_freshness_coordination_v367.py":{"blob":"dc1105427694ab0301872fceca933ba1844ff9a5","sha256":"15f3c0968bae03264c667a708dbe11517455f13797a4a05db50b7a4a27fe8796","bytes":5010}},"files":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"7301732d618f736f0ccdb59434d9b82f5864ab21","sha256":"cc405d93e55e1343f951e8fd208d0afd4301b307c20cc87a389416e077a6551f","bytes":24867},"auto_update_all.py":{"blob":"a266f6549d3ca0934fca39a44203d025c6c14bbc","sha256":"5683b6da1a59213a1aba83ab8a3f426ea32caed783264d0c97aaa8a87449be9b","bytes":80263},"integrity_manifest.json":{"blob":"ef8214c6feed0ffdfc532d20ea685bb636bbbde7","sha256":"f82ef5fba1f1ac958006d95097ba1fdae0f4ab049dacf7e9dffb7d64d30e29bd","bytes":326408},"test_auxiliary_freshness_coordination_v367.py":{"blob":"980e90c5be086980e7aa83b34b4aef2b26b69bde","sha256":"c181d36418601a71efc1662d5c365d5cfc5547f2d13bcfe8ca4de8ebb5a4cb28","bytes":6321}}}''')

# Two immutable, narrowly scoped transitions; do not change the older review pins.
SCOPE_EXPECTED=json.loads(r'''{"baseline_commit":"6c4a24cdfab94254aa26cd2d3c81847f978f1c74","candidate_commit":"4f4d4dd0c4952f5a15cdcfcdc16589a797be119f","baseline":{"auto_update_all.py":{"blob":"a266f6549d3ca0934fca39a44203d025c6c14bbc","sha256":"5683b6da1a59213a1aba83ab8a3f426ea32caed783264d0c97aaa8a87449be9b","bytes":80263},"update_promo_events.py":{"blob":"1b290b3852988659d0caf09d36c4f4945ef0d33d","sha256":"bd6ee6dfdb415b23c51e05be8aec10929768a50b333f6cac408b26b8845b2e68","bytes":78689},"update_purchase_sources.py":{"blob":"d0735836abd00e55d31f1b2e2de804f1acf06f33","sha256":"0052e38b22da417811a1d5391c9ccf9449c58509528f264587b53813c831ce22","bytes":37289},"integrity_manifest.json":{"blob":"ea6f91d58fff827a6ac4927605bb367910d1d10e","sha256":"9a156ffc85264557dc0624d40dc2c0e12130200a07063f3f7888bc19a430f5f0","bytes":326765}},"files":{"auto_update_all.py":{"blob":"fc3dd17f34d407b97b2277887e2932182ea71217","sha256":"37ba9bf09fadb79553edd822328b86ce5a30a8151672fe0d6afe3f362ab1cae3","bytes":80451},"update_promo_events.py":{"blob":"70665d8c93adfa65f1fc28b24051561755e024be","sha256":"1b84c3ee2aa16d8fbb9b2e07c7d779da01ae99582c9404b5c6a6119dc3894ed4","bytes":79745},"update_purchase_sources.py":{"blob":"cb6f423528f449dfc704eebea4e0f8b3df6c5282","sha256":"8538ee95280bb8b376bb14187103ce9a2d78ab480e1130bc0c383d7153584f0f","bytes":37589},"execution/tests/test_registry_validation_scope_20261202.py":{"blob":"aba6fb5f4b8b8af68804b49ba471dcf67651473c","sha256":"845135553ea90055fc11da3f251bc9f56c0b760ab89abac353ea9e5297797d5a","bytes":5106},"integrity_manifest.json":{"blob":"a40b1d400f2e564c36268e73a6806663b55bdfff","sha256":"41ce818dcad795a658e5906f1069e6b4bb4042e3ccb5f792a89f785f1dbcdd0e","bytes":326944}}}''')
DIAGNOSTIC_EXPECTED=json.loads(r'''{"baseline_commit":"4f4d4dd0c4952f5a15cdcfcdc16589a797be119f","candidate_commit":"bbe659ed6a8051af0a68d9eaa0ade01d8d910563","baseline":{"auto_update_all.py":{"blob":"fc3dd17f34d407b97b2277887e2932182ea71217","sha256":"37ba9bf09fadb79553edd822328b86ce5a30a8151672fe0d6afe3f362ab1cae3","bytes":80451},"static_data_publish_gate.py":{"blob":"e895b62f42786237759e2bb20adfd483f245064f","sha256":"2530eaabdcb2b6530ee63e155a5b95653ec37f9e6a86781b94091b6cced8f2c1","bytes":16097},"execution/tests/test_registry_validation_scope_20261202.py":{"blob":"aba6fb5f4b8b8af68804b49ba471dcf67651473c","sha256":"845135553ea90055fc11da3f251bc9f56c0b760ab89abac353ea9e5297797d5a","bytes":5106},"integrity_manifest.json":{"blob":"a40b1d400f2e564c36268e73a6806663b55bdfff","sha256":"41ce818dcad795a658e5906f1069e6b4bb4042e3ccb5f792a89f785f1dbcdd0e","bytes":326944}},"files":{"auto_update_all.py":{"blob":"eb8c20a66f19c4c6188603383ba2c9b8ffc60e47","sha256":"b8159ab1b6bdb671a0716a6edd81dd4682e9d7d8979685ad48a5c274625f42dc","bytes":80555},"static_data_publish_gate.py":{"blob":"95846e8ffe9226dc9d8fabc942446fe5c0de3772","sha256":"966fa7b9f6dd078eb3ff7a1b65e8ca06e03c93f9f32b84882dbe852b209ab55f","bytes":16411},"execution/tests/test_registry_validation_scope_20261202.py":{"blob":"30bda49dc8432d5ed0d451fe340c5b310af9c47f","sha256":"13632bd0148c0982ea602966d33760e4666410a65d43862a8eb77caa56ba5c0d","bytes":7118},"integrity_manifest.json":{"blob":"dfbe266e5dcc90f2751a1590b7b20f34db679c5e","sha256":"12ecdf8b2af4b913f0df296ec3646bacbed55ea4907f24bab191130186978c61","bytes":326944}}}''')
# Exact venue-filter descendant. The two earlier registry pins stay unchanged.
VENUE_EXPECTED=json.loads(r'''{"baseline_commit":"ff0fb88ab486e4f878159f3a91865aff3818deca","candidate_commit":"918d12e9ab4185aa8abe79939c81d8c0119a0759","baseline":{"update_promo_events.py":{"blob":"70665d8c93adfa65f1fc28b24051561755e024be","sha256":"1b84c3ee2aa16d8fbb9b2e07c7d779da01ae99582c9404b5c6a6119dc3894ed4","bytes":79745},"integrity_manifest.json":{"blob":"fdbb395a9c1f88adaf469a7b6608eaf973356c71","sha256":"f810a677f8f785a8962fbc06aeb5e63dc14b62a05d8a822a837e430998a133d0","bytes":329362}},"files":{"update_promo_events.py":{"blob":"03fd2427726d6b20d125b3ebe5565542b0189bc9","sha256":"6a3de15744c330788604abc34f729a9f4fa245e38da5a6560d7608b565ed5a7d","bytes":80149},"execution/tests/test_promo_event_venue_20261206.py":{"blob":"b6b6a0d8db3083502dfa270be28cdde2d94f4d80","sha256":"995bd71ee3b317cd8534774290352f401fb7a1144a5781a34dddc77221051d05","bytes":4141},"integrity_manifest.json":{"blob":"23ed0104e65efcc3b4f7b8da0e1ad9924b61ebba","sha256":"0cfff370e33cc1e294e3c02d2b74782c184d7abd3a39c861a7f8c538cd38a174","bytes":329533}}}''')
VENUE_LIVE_PINS={path:pin for path,pin in VENUE_EXPECTED['files'].items()
                 if path!='integrity_manifest.json'}
SCOPE_LIVE_PINS={**SCOPE_EXPECTED['files'], **DIAGNOSTIC_EXPECTED['files'], **VENUE_LIVE_PINS}
# Exact publication pagination successor; preserve the earlier AUX workflow pin.
PUBLISH_CHECK_EXPECTED=json.loads(r'''{"baseline_commit":"d6e1700b2150abb3d657abde8c0dc7472c30a6a6","candidate_commit":"f47a250efc15eabfb9af326469d621fcd63bf376","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"a2fb33cc7c02cc8df4ef3dc638fc26bca1131fed","sha256":"4ff015d1bba90958a3a9f2b5e7f38bdcf03924bf6457a52ac74a6a8d3c8ce5ef","bytes":14842},".github/workflows/tcg-static-data-refresh.yml":{"blob":"7301732d618f736f0ccdb59434d9b82f5864ab21","sha256":"cc405d93e55e1343f951e8fd208d0afd4301b307c20cc87a389416e077a6551f","bytes":24867},"scripts/publish_candidate_pr.sh":{"blob":"15c7290e3ed942eece53fc4e31feb6b6804ee0ca","sha256":"eed93ba71d8c553c75490f94ed88dcc50d2fa5693db7dc9f3352f3b380b4f585","bytes":5036},"test_workflow_publish_safety_v363.py":{"blob":"34a4b22efb9b4e120b95e663754c70fbe3605ebc","sha256":"4bfc423ad835de49fbd8b34b389b8920ade58f55e0d42befbbda381c22b9b86e","bytes":5810},"integrity_manifest.json":{"blob":"abf11153958461c13ed0e7f3728f9ed6827c2f76","sha256":"5be1ccbca98ee935df78a74849d9d39a4f50f839835dacf78c09f240f7814d7c","bytes":326945}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"ef31223c493f6ece27f6e6b2125c7213368cbae1","sha256":"3e3d913f424e3fc58a7a3c3d03d7c5aeaf84ceffbfe44a0dfc5e6b445a0c5369","bytes":14647},".github/workflows/tcg-static-data-refresh.yml":{"blob":"611f209cd1743cafd6723e673d46b694eaad49ea","sha256":"2786fa97d29ed05f723078fc01707b943438835d90d30581d5a85760ee0f1b7e","bytes":24672},"scripts/publish_candidate_pr.sh":{"blob":"c4dc72a514b88b5d4379a00d275ea02258a0a53a","sha256":"6aaa8fedfa40845943f829324cdae505a0b6558220668b755bb1a9fd248f01d1","bytes":4817},"test_workflow_publish_safety_v363.py":{"blob":"46ecddc2bbe9a4a4447bcc1a02ce69de317c4c7b","sha256":"6e930a78f137d10e44e7f41d17766c4fce9b2a59b7e79844f64556084fd1a342","bytes":8146},"scripts/candidate_check_runs.sh":{"blob":"631bf0761d77b29c221508f2a5807ad4d20015b8","sha256":"0fbae2213ab2b563f6f9eac76ebfef46a4a1c9971e3633e38d8814aec77f8487","bytes":1307},"integrity_manifest.json":{"blob":"c4185aedf6812018ca10214e71af75ac4150079c","sha256":"57df90a5f65827c9568f151afe5f37bacd1d6e350ca5005b2f6bf799024b183f","bytes":327097}}}''')
PUBLISH_CHECK_INTEGRATION=json.loads(r'''{"base":"e8bebc6b9d00eaec377dedb892bbe7be470d9c13","commit":"a69898bfd72a5bfb7f6050a21ae2ed76817156cd","base_manifest":{"blob":"caf5e7de1070127d7585f94e54e3519c3ca689d7","sha256":"c1160bae62eb873ce9bc2aa8d4a709b17544398e0de0a1b267047babaec5102d","bytes":326946},"manifest":{"blob":"8a6e4c8254e94ef929fa7c25296f6a118a277c2b","sha256":"f1cb2f0785afb0ac0a507911d036b1978d02ed92144c1fa62f38509416c1c50e","bytes":327098}}''')

PUBLISH_REVIEW_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"4b8f11fceb8fb695c8c3cea058d4ec7bb4a7f76b","candidate_commit":"9307180f0fa3cd29370079fa3417248e6101cca2","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"ef31223c493f6ece27f6e6b2125c7213368cbae1","sha256":"3e3d913f424e3fc58a7a3c3d03d7c5aeaf84ceffbfe44a0dfc5e6b445a0c5369","bytes":14647},"test_grading_company_watch_protected_publish_v335.py":{"blob":"4c4fabc64b700704538a7dc7a68e1edafcfc961f","sha256":"ff7725e1488ddd762a8942b0f5890dd0042e59fdcba31b237ab6d5bd1bba85ed","bytes":5486},"integrity_manifest.json":{"blob":"0723bf7cb518ae9a6bc1b369744f2138bbf695b6","sha256":"1bfe70ad44a3430ddb1a60a105568f4f04502e1892d9283ce01089cd2982011e","bytes":327098}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"21342feaff7dba238cfd3256c6f2363b6a96f438","sha256":"564cc31f24c5089a9488967c54e807652480cb46b6425eab61b5b531861bec0e","bytes":15732},"test_grading_company_watch_protected_publish_v335.py":{"blob":"761b31983e3677fda7ebbbfcd4453fd80274ff64","sha256":"ca67c56e2f43f499bd5f433e15b8bc47874d014d3027678cd12ea0d712cdb18d","bytes":8231},"integrity_manifest.json":{"blob":"c96b4723e6f582403f8ca98ec6cad67e6c6db519","sha256":"e6a9451c487d12815e3041281c9e9b482bcea148e2453a410991d1eb0f5b406f","bytes":327098}}}''')

PUBLISH_STAGED_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"40570c306aa742398642aabde0659606248e3887","candidate_commit":"f32162a6785c635e50679a27c8168678c7c8241a","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"21342feaff7dba238cfd3256c6f2363b6a96f438","sha256":"564cc31f24c5089a9488967c54e807652480cb46b6425eab61b5b531861bec0e","bytes":15732},"test_grading_company_watch_protected_publish_v335.py":{"blob":"761b31983e3677fda7ebbbfcd4453fd80274ff64","sha256":"ca67c56e2f43f499bd5f433e15b8bc47874d014d3027678cd12ea0d712cdb18d","bytes":8231},"integrity_manifest.json":{"blob":"e233d88ad7d727b189e2e2b6ef71a94ce23dc9d8","sha256":"b8c6745e2f9a0aeb71311c3ad263d65ec07bdfddd650a8810379df3ed701244a","bytes":327098}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"2437f10f7cda6bb02d2c8500a67d488ff173da2f","sha256":"bae90c5991a6ad1855022d71ceeb7cef89232238098c0820c918b4c35fc97cd3","bytes":16808},"test_grading_company_watch_protected_publish_v335.py":{"blob":"364c07b4833626857086c56caf8ee6f6abfc3653","sha256":"7be51d9ebf60e334784e44ce4cb9d07851ded6309448da8e2133d2239094d017","bytes":9782},"integrity_manifest.json":{"blob":"dd15a850cbf45a7656ffab4ac9794a99925163e0","sha256":"eae6461ffc1abc30d16f8935e0350bd7bc2d86a373dfc1d4d98db974dacf7525","bytes":327098}}}''')

PUBLISH_STATIC_REVIEW_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"e940e56015e3e48cdd31aa48ab9c278b6fca210d","candidate_commit":"586dca232b29e75da21f1d6dc1a4f23a21001585","baseline":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"611f209cd1743cafd6723e673d46b694eaad49ea","sha256":"2786fa97d29ed05f723078fc01707b943438835d90d30581d5a85760ee0f1b7e","bytes":24672},"test_workflow_publish_safety_v363.py":{"blob":"46ecddc2bbe9a4a4447bcc1a02ce69de317c4c7b","sha256":"6e930a78f137d10e44e7f41d17766c4fce9b2a59b7e79844f64556084fd1a342","bytes":8146},"integrity_manifest.json":{"blob":"248bf44c2654fba32c6bd48c5eb14f3066eda9ec","sha256":"ff6cce4ab018ec5e7431e7589db086db0e3298161b22fe9e6202c80ccb025b85","bytes":327098}},"files":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"72f1aef3ee2d520a131a315fa0dae9d885377581","sha256":"1e6146d6adcc968e55426004e2f2dd2c02354482de5d7c72aa0d821a22070511","bytes":26199},"test_workflow_publish_safety_v363.py":{"blob":"e4212463be81d940207be6496e7fec1ba6cfe333","sha256":"aeff60089b9997b1b8f07383266397c4a518483e15742e3bd0bc9f4bf2bbbaa5","bytes":11339},"integrity_manifest.json":{"blob":"0c90440946ba027f5982eeb0a7f2f13d64ebba4f","sha256":"26b24f29cca4fb0099e9898987416a52953b11b0ef1c5d20d20497ddb396230e","bytes":327099}}}''')

PUBLISH_MAIN_REF_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"81a28cfe88192d9a4e3fd9d87f70a411268f0e31","candidate_commit":"437d67817ea64c058b326f8c59a40cc71ffb875e","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"595b247cecc63ecaf281128c2d86e0364cb3f117","sha256":"e5ab82dd6c94b4a3c34bba9c58154037f8733b661d8bce00577c7cc2982ae6e0","bytes":18363},".github/workflows/tcg-static-data-refresh.yml":{"blob":"fee79e710436ce7ed328b806581b9634c0cbedc9","sha256":"eacd547b15334b72ccea1db84b851107c195a6d7a4b688b9efa2b7bb44b3ab03","bytes":26985},"test_grading_company_watch_protected_publish_v335.py":{"blob":"4a3ba97cc200f803e08704a452dac83a5802c4ad","sha256":"b1d869d291b09ec839ebd96a251fb225ef6566f55c996a6602d3e732e14fc3db","bytes":14074},"test_workflow_publish_safety_v363.py":{"blob":"8b1e4559d72bca8840cf02fc7505517edea9249a","sha256":"d10ebe303e647e17b8e405127386032efd26fc82c1002f7e458d39b0d7d92f77","bytes":15091},"integrity_manifest.json":{"blob":"1e2d8f02c652a37b1415691c0924139413d3880c","sha256":"8b79be3570e8f23674da46add6abc6ca120c1d29b5a55e952dba1794a3f355f5","bytes":327100}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"bf82938e7e2c97fd765f4c67837113d25aba0fd3","sha256":"3e2ee9e01a3fc55efbb8b19b40c1b4cef4a0d85bf8b0cecef0add9149b5210ee","bytes":19352},".github/workflows/tcg-static-data-refresh.yml":{"blob":"ccfd3deb1aa3c649edc036581fb76a5fb6a280ff","sha256":"1ff0e2e3914bb97e1651ab6419ce95774f099c4876bd46c8dc2636b1a3b95360","bytes":27974},"test_grading_company_watch_protected_publish_v335.py":{"blob":"05a0718075f8bc08a48b5b31f6e7ed06b2a97097","sha256":"152d4b14627474c2960a066d095c40564f7cc5e17dba16439c1efcf0e6360c60","bytes":14043},"test_workflow_publish_safety_v363.py":{"blob":"1f95ba6053789d94f8fd01672c8e2b10890a6cbd","sha256":"ae3d5534400bd0fe80a93527bb6386a8162db260d6d09625cc8fe839fe5f22f7","bytes":19058},"integrity_manifest.json":{"blob":"156deaf206c0157b08784e41c31693bfb95d9736","sha256":"edc24e912fcc780048aafa498d31e48e43d6c2f62bf9d8349efe839f5e168423","bytes":327100}}}''')
PUBLISH_FINAL_INDEX_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"a7a61a70bdfb9847ae58681d77b914a8e011d410","candidate_commit":"c40576ad36040da14bcb1ecbd1090ce0f34cce01","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"5062518a3ff904b5f746e21447e1830bb6a9e6e8","sha256":"82fc8c8ff4bcfe1aac1beec4751b01e354d14ca443cb29d5cc429782f0abe7a0","bytes":17758},"test_grading_company_watch_protected_publish_v335.py":{"blob":"63bd0d677ff33f1bdc3cf743a388aecd5e290279","sha256":"dbbc23a73dcb1040fa0f3247e1370cc25e43d241b2a59bbf353f70b523291e23","bytes":10745},"integrity_manifest.json":{"blob":"4009ff285ce2e5998f215f7186b3ef88a8c74f21","sha256":"696bf9711b4c4db44078c1397813432b1a994caddb0b2464b7580ae0831aafea","bytes":327100}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"595b247cecc63ecaf281128c2d86e0364cb3f117","sha256":"e5ab82dd6c94b4a3c34bba9c58154037f8733b661d8bce00577c7cc2982ae6e0","bytes":18363},"test_grading_company_watch_protected_publish_v335.py":{"blob":"4a3ba97cc200f803e08704a452dac83a5802c4ad","sha256":"b1d869d291b09ec839ebd96a251fb225ef6566f55c996a6602d3e732e14fc3db","bytes":14074},"integrity_manifest.json":{"blob":"355282037659e5b7dd9bd6965d436f1fcf301417","sha256":"46683efaad2559d2d3f18dc2f1ff32ea22a5cc1b6cb257bc1603bdbe09e2f473","bytes":327100}}}''')
PUBLISH_STATIC_DIFF_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"ddb113fda77b5ec99ed07f3e47ad3df51fe8ee78","candidate_commit":"4b12b100a5501a083bae0fce5a804454ca56bc61","baseline":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"72f1aef3ee2d520a131a315fa0dae9d885377581","sha256":"1e6146d6adcc968e55426004e2f2dd2c02354482de5d7c72aa0d821a22070511","bytes":26199},"test_workflow_publish_safety_v363.py":{"blob":"e4212463be81d940207be6496e7fec1ba6cfe333","sha256":"aeff60089b9997b1b8f07383266397c4a518483e15742e3bd0bc9f4bf2bbbaa5","bytes":11339},"integrity_manifest.json":{"blob":"21b2a170708fe3013bd732128d38d5090ca2de87","sha256":"ab3f4099b4ae089f954bee15d3f6a52dc9bdc6273e1e50ad92998a0ed4573aeb","bytes":327100}},"files":{".github/workflows/tcg-static-data-refresh.yml":{"blob":"fee79e710436ce7ed328b806581b9634c0cbedc9","sha256":"eacd547b15334b72ccea1db84b851107c195a6d7a4b688b9efa2b7bb44b3ab03","bytes":26985},"test_workflow_publish_safety_v363.py":{"blob":"8b1e4559d72bca8840cf02fc7505517edea9249a","sha256":"d10ebe303e647e17b8e405127386032efd26fc82c1002f7e458d39b0d7d92f77","bytes":15091},"integrity_manifest.json":{"blob":"52e1ee4b4297326b3ed08512f8697e332c82a37a","sha256":"838cd0f9949908983fb61c4fd344cc17b8b24284a0b8c0f350add981ee5f4f5a","bytes":327100}}}''')
PUBLISH_WORKTREE_GATE_EXPECTED=json.loads(r'''{"baseline_commit":"78c20f8c0c6605e18c93a3bb26b67ad2a24f8a69","candidate_commit":"b55611699c9c8f21f6729a5b248e08e85c391e63","baseline":{".github/workflows/grading-company-watch.yml":{"blob":"2437f10f7cda6bb02d2c8500a67d488ff173da2f","sha256":"bae90c5991a6ad1855022d71ceeb7cef89232238098c0820c918b4c35fc97cd3","bytes":16808},"test_grading_company_watch_protected_publish_v335.py":{"blob":"364c07b4833626857086c56caf8ee6f6abfc3653","sha256":"7be51d9ebf60e334784e44ce4cb9d07851ded6309448da8e2133d2239094d017","bytes":9782},"integrity_manifest.json":{"blob":"fa1e6d6fced4a51105fa70fafcee891a88ed3d1b","sha256":"34dcd15054eacf067655885c419b5421d69c5c6218e8e6d120dcbca328a47c53","bytes":327099}},"files":{".github/workflows/grading-company-watch.yml":{"blob":"5062518a3ff904b5f746e21447e1830bb6a9e6e8","sha256":"82fc8c8ff4bcfe1aac1beec4751b01e354d14ca443cb29d5cc429782f0abe7a0","bytes":17758},"test_grading_company_watch_protected_publish_v335.py":{"blob":"63bd0d677ff33f1bdc3cf743a388aecd5e290279","sha256":"dbbc23a73dcb1040fa0f3247e1370cc25e43d241b2a59bbf353f70b523291e23","bytes":10745},"integrity_manifest.json":{"blob":"d36f72c275886af145ad0e5dc910f41158eeb4a5","sha256":"72e3f21d452dfb43ba808a197f3b06c6d2404a49f493879fcd596f3677de428f","bytes":327100}}}''')

@live_request
def scope_successor_evidence(root, reader, pinning, name, previous_pin, previous_commit):
    """Verify exact ancestry, both manifest deltas and current tracked/live bytes."""
    assert root == ROOT
    assert name in ('auto_update_all.py', 'update_promo_events.py',
                    'update_purchase_sources.py', 'static_data_publish_gate.py')
    transition = SCOPE_EXPECTED if name in SCOPE_EXPECTED['baseline'] else DIAGNOSTIC_EXPECTED
    assert previous_pin == transition['baseline'][name], name
    reader('merge-base','--is-ancestor',previous_commit,SCOPE_EXPECTED['baseline_commit'])
    historical = pinning(previous_commit,name,previous_pin)
    assert historical == pinning(SCOPE_EXPECTED['baseline_commit'],name,previous_pin)
    assert historical == pinning(transition['baseline_commit'],name,previous_pin)
    combined={}
    for proof in (SCOPE_EXPECTED, DIAGNOSTIC_EXPECTED):
        base,candidate=proof['baseline_commit'],proof['candidate_commit']
        assert reader('rev-list','--parents','-n','1',candidate).decode().split()==[candidate,base]
        rows=immutable_source_evidence(root,proof,reader,pinning)
        reader('merge-base','--is-ancestor',candidate,'HEAD')
        before=json.loads(pinning(base,'integrity_manifest.json',proof['baseline']['integrity_manifest.json']))
        for path,pin in proof['files'].items():
            if path!='integrity_manifest.json':
                before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
        assert before==json.loads(rows['integrity_manifest.json']), 'scope manifest delta'
        combined.update(rows)
    venue=VENUE_EXPECTED
    venue_base,venue_candidate=venue['baseline_commit'],venue['candidate_commit']
    promo='update_promo_events.py'
    reader('merge-base','--is-ancestor',DIAGNOSTIC_EXPECTED['candidate_commit'],venue_base)
    reader('merge-base','--is-ancestor',venue_candidate,'HEAD')
    assert venue['baseline'][promo]==SCOPE_EXPECTED['files'][promo],promo
    assert pinning(venue_base,promo,venue['baseline'][promo])==combined[promo],promo
    venue_files=immutable_source_evidence(root,venue,reader,pinning)
    venue_manifest=json.loads(venue_files['integrity_manifest.json'])['files']
    for path,pin in VENUE_LIVE_PINS.items():
        assert venue_manifest[path]=={'bytes':pin['bytes'],'sha256':pin['sha256']},path
        combined[path]=venue_files[path]
    manifest_path=root/'integrity_manifest.json'
    assert manifest_path.is_file() and not manifest_path.is_symlink()
    raw=read_live(manifest_path)
    assert raw==reader('show','HEAD:integrity_manifest.json')
    current_manifest=json.loads(raw)['files']
    live_pins=dict(SCOPE_LIVE_PINS)
    for path,pin in SCOPE_LIVE_PINS.items():
        if path=='integrity_manifest.json': continue
        target=root/path
        assert target.is_file()
        for part in (target,*target.parents):
            assert not part.is_symlink(),path
            if part==root: break
        live=read_live(target)
        if path==promo and live!=combined[path]:
            from execution.event_category_copy_successor_20261206 import validate_category_copy
            approved,pin=validate_category_copy(root,path,combined[path])
            assert live==approved==pinning('HEAD',path,pin),path
            combined[path],live_pins[path]=approved,pin
        elif path=='auto_update_all.py' and live!=combined[path]:
            # Verify the historical executor, then the precise child HTTP budget change.
            base='3b62146623549b5b1fdc48c33a87aa0e7cd44006'
            candidate='4cbf57d7426fdd8ff01c60065f583b25399cd381'
            assert reader('rev-list','--parents','-n','1',candidate).decode().split()==[candidate,base]
            reader('merge-base','--is-ancestor',candidate,'HEAD')
            assert pinning(base,path,pin)==combined[path],path
            pin={'blob': 'a9fccf6ac9e3110394ed24e82500050e36b47f1e', 'bytes': 80798, 'sha256': 'fdd64551b879f12eaea0527dcbad8760b820a3d7a3039c9744905c556309ed02'}
            approved=pinning(candidate,path,pin)
            budget=_aux_attempt_budget_scope()
            if budget and live==budget[path][0]:
                approved,pin=budget[path]
            elif live != approved:
                approved,pin=_integration_status_successor(approved, budget)
            assert live==approved==pinning('HEAD',path,pin),path
            combined[path],live_pins[path]=approved,pin
        elif path=='static_data_publish_gate.py':
            budget=_aux_attempt_budget_scope()
            if budget:
                combined[path],pin=budget[path]
                live_pins[path]=pin
            assert live==combined[path]==pinning('HEAD',path,pin),path
        else:
            assert live==combined[path]==pinning('HEAD',path,pin),path
        assert current_manifest[path]=={'bytes':pin['bytes'],'sha256':pin['sha256']},path
    return combined[name],live_pins[name]


def git(*args): return read(ROOT,*args)
def pinned(ref,name,pin, *, reader=None):
    reader = git if reader is None else reader
    assert reader('ls-tree','-z',ref,'--',name)==('100644 blob '+pin['blob']+'\t'+name+'\0').encode(),name
    raw=reader('show',ref+':'+name)
    assert len(raw)==pin['bytes'] and hashlib.sha256(raw).hexdigest()==pin['sha256'],name
    return raw
@live_request
def publish_check_successor_evidence():
    e=PUBLISH_CHECK_EXPECTED
    integrated=PUBLISH_CHECK_INTEGRATION
    base,candidate=e['baseline_commit'],e['candidate_commit']
    name='.github/workflows/tcg-static-data-refresh.yml'
    assert e['baseline'][name]==AUX_EXPECTED['files'][name]
    git('merge-base','--is-ancestor',AUX_EXPECTED['candidate_commit'],base)
    assert git('rev-list','--parents','-n','1',candidate).decode().split()==[candidate,base]
    rows=immutable_source_evidence(ROOT,e,git,pinned)
    manifest_name='integrity_manifest.json'
    added='scripts/candidate_check_runs.sh'
    assert git('ls-tree','-z',base,'--',added)==b''
    assert git('ls-tree','-z',integrated['base'],'--',added)==b''
    assert git('rev-list','--parents','-n','1',integrated['commit']).decode().split()==[
        integrated['commit'],integrated['base'],candidate]
    git('merge-base','--is-ancestor',integrated['commit'],'HEAD')
    git('merge-base','--is-ancestor',candidate,'HEAD')
    assert git('diff','--no-renames','--name-only','-z',integrated['base'],
               integrated['commit']).decode().split('\0')==sorted(e['files'])+['']
    before=json.loads(pinned(base,manifest_name,e['baseline'][manifest_name]))
    merged=json.loads(pinned(integrated['base'],manifest_name,integrated['base_manifest']))
    for path,pin in e['baseline'].items():
        if path!=manifest_name:
            assert pinned(integrated['base'],path,pin)==pinned(base,path,pin)
    for path,pin in e['files'].items():
        if path==manifest_name: continue
        assert pinned(integrated['commit'],path,pin)==rows[path]
        entry={'bytes':pin['bytes'],'sha256':pin['sha256']}
        before['files'][path]=entry
        merged['files'][path]=entry
    assert before==json.loads(rows[manifest_name]), 'publication source manifest delta'
    assert merged==json.loads(pinned(integrated['commit'],manifest_name,integrated['manifest'])), 'publication integration manifest delta'
    # Exact successor: collection remains active, but an unreviewed snapshot
    # is retained as evidence before opening a predictably failing PR.
    gate=PUBLISH_REVIEW_GATE_EXPECTED
    gate_base,gate_candidate=gate['baseline_commit'],gate['candidate_commit']
    git('merge-base','--is-ancestor',integrated['commit'],gate_base)
    assert git('rev-list','--parents','-n','1',gate_candidate).decode().split()==[
        gate_candidate,gate_base]
    workflow='.github/workflows/grading-company-watch.yml'
    assert gate['baseline'][workflow]==e['files'][workflow]
    assert pinned(gate_base,workflow,gate['baseline'][workflow])==rows[workflow]
    gate_rows=immutable_source_evidence(ROOT,gate,git,pinned)
    git('merge-base','--is-ancestor',gate_candidate,'HEAD')
    gate_before=json.loads(pinned(gate_base,manifest_name,gate['baseline'][manifest_name]))
    for path,pin in gate['files'].items():
        if path!=manifest_name:
            gate_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert gate_before==json.loads(gate_rows[manifest_name]), 'review gate manifest delta'
    rows.update(gate_rows)
    staged=PUBLISH_STAGED_GATE_EXPECTED
    staged_base,staged_candidate=staged['baseline_commit'],staged['candidate_commit']
    git('merge-base','--is-ancestor',gate_candidate,staged_base)
    assert git('rev-list','--parents','-n','1',staged_candidate).decode().split()==[
        staged_candidate,staged_base]
    for path in staged['baseline']:
        if path!=manifest_name:
            assert staged['baseline'][path]==gate['files'][path],path
            assert pinned(staged_base,path,staged['baseline'][path])==gate_rows[path],path
    staged_rows=immutable_source_evidence(ROOT,staged,git,pinned)
    git('merge-base','--is-ancestor',staged_candidate,'HEAD')
    staged_before=json.loads(pinned(staged_base,manifest_name,staged['baseline'][manifest_name]))
    for path,pin in staged['files'].items():
        if path!=manifest_name:
            staged_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert staged_before==json.loads(staged_rows[manifest_name]), 'staged gate manifest delta'
    rows.update(staged_rows)
    static=PUBLISH_STATIC_REVIEW_GATE_EXPECTED
    static_base,static_candidate=static['baseline_commit'],static['candidate_commit']
    git('merge-base','--is-ancestor',staged_candidate,static_base)
    assert git('rev-list','--parents','-n','1',static_candidate).decode().split()==[
        static_candidate,static_base]
    for path in static['baseline']:
        if path!=manifest_name:
            assert static['baseline'][path]==e['files'][path],path
            assert pinned(static_base,path,static['baseline'][path])==rows[path],path
    static_rows=immutable_source_evidence(ROOT,static,git,pinned)
    git('merge-base','--is-ancestor',static_candidate,'HEAD')
    static_before=json.loads(pinned(static_base,manifest_name,static['baseline'][manifest_name]))
    for path,pin in static['files'].items():
        if path!=manifest_name:
            static_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert static_before==json.loads(static_rows[manifest_name]), 'static review gate manifest delta'
    rows.update(static_rows)
    worktree=PUBLISH_WORKTREE_GATE_EXPECTED
    worktree_base,worktree_candidate=worktree['baseline_commit'],worktree['candidate_commit']
    git('merge-base','--is-ancestor',static_candidate,worktree_base)
    assert git('rev-list','--parents','-n','1',worktree_candidate).decode().split()==[
        worktree_candidate,worktree_base]
    for path in worktree['baseline']:
        if path!=manifest_name:
            assert worktree['baseline'][path]==staged['files'][path],path
            assert pinned(worktree_base,path,worktree['baseline'][path])==rows[path],path
    worktree_rows=immutable_source_evidence(ROOT,worktree,git,pinned)
    git('merge-base','--is-ancestor',worktree_candidate,'HEAD')
    worktree_before=json.loads(pinned(worktree_base,manifest_name,worktree['baseline'][manifest_name]))
    for path,pin in worktree['files'].items():
        if path!=manifest_name:
            worktree_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert worktree_before==json.loads(worktree_rows[manifest_name]), 'worktree gate manifest delta'
    rows.update(worktree_rows)
    diffgate=PUBLISH_STATIC_DIFF_GATE_EXPECTED
    diffgate_base,diffgate_candidate=diffgate['baseline_commit'],diffgate['candidate_commit']
    git('merge-base','--is-ancestor',worktree_candidate,diffgate_base)
    assert git('rev-list','--parents','-n','1',diffgate_candidate).decode().split()==[
        diffgate_candidate,diffgate_base]
    for path in diffgate['baseline']:
        if path!=manifest_name:
            assert diffgate['baseline'][path]==static['files'][path],path
            assert pinned(diffgate_base,path,diffgate['baseline'][path])==rows[path],path
    diffgate_rows=immutable_source_evidence(ROOT,diffgate,git,pinned)
    git('merge-base','--is-ancestor',diffgate_candidate,'HEAD')
    diffgate_before=json.loads(pinned(diffgate_base,manifest_name,diffgate['baseline'][manifest_name]))
    for path,pin in diffgate['files'].items():
        if path!=manifest_name:
            diffgate_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert diffgate_before==json.loads(diffgate_rows[manifest_name]), 'static diff gate manifest delta'
    rows.update(diffgate_rows)
    finalgate=PUBLISH_FINAL_INDEX_GATE_EXPECTED
    finalgate_base,finalgate_candidate=finalgate['baseline_commit'],finalgate['candidate_commit']
    git('merge-base','--is-ancestor',diffgate_candidate,finalgate_base)
    git('merge-base','--is-ancestor',worktree_candidate,finalgate_base)
    assert git('rev-list','--parents','-n','1',finalgate_candidate).decode().split()==[
        finalgate_candidate,finalgate_base]
    for path in finalgate['baseline']:
        if path!=manifest_name:
            assert finalgate['baseline'][path]==worktree['files'][path],path
            assert pinned(finalgate_base,path,finalgate['baseline'][path])==rows[path],path
    finalgate_rows=immutable_source_evidence(ROOT,finalgate,git,pinned)
    git('merge-base','--is-ancestor',finalgate_candidate,'HEAD')
    finalgate_before=json.loads(pinned(finalgate_base,manifest_name,finalgate['baseline'][manifest_name]))
    for path,pin in finalgate['files'].items():
        if path!=manifest_name:
            finalgate_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert finalgate_before==json.loads(finalgate_rows[manifest_name]), 'final index gate manifest delta'
    rows.update(finalgate_rows)
    refgate=PUBLISH_MAIN_REF_GATE_EXPECTED
    refgate_base,refgate_candidate=refgate['baseline_commit'],refgate['candidate_commit']
    for previous in (diffgate_candidate,worktree_candidate,finalgate_candidate):
        git('merge-base','--is-ancestor',previous,refgate_base)
    assert git('rev-list','--parents','-n','1',refgate_candidate).decode().split()==[
        refgate_candidate,refgate_base]
    previous_pins={**diffgate['files'],**finalgate['files']}
    for path in refgate['baseline']:
        if path!=manifest_name:
            assert refgate['baseline'][path]==previous_pins[path],path
            assert pinned(refgate_base,path,refgate['baseline'][path])==rows[path],path
    refgate_rows=immutable_source_evidence(ROOT,refgate,git,pinned)
    git('merge-base','--is-ancestor',refgate_candidate,'HEAD')
    refgate_before=json.loads(pinned(refgate_base,manifest_name,refgate['baseline'][manifest_name]))
    for path,pin in refgate['files'].items():
        if path!=manifest_name:
            refgate_before['files'][path]={'bytes':pin['bytes'],'sha256':pin['sha256']}
    assert refgate_before==json.loads(refgate_rows[manifest_name]), 'main ref gate manifest delta'
    rows.update(refgate_rows)
    current_pins={**e['files'],**gate['files'],**staged['files'],**static['files'],**worktree['files'],**diffgate['files'],**finalgate['files'],**refgate['files']}
    target=ROOT/manifest_name
    assert target.is_file() and not target.is_symlink()
    raw=read_live(target)
    assert raw==git('show','HEAD:'+manifest_name)
    manifest=json.loads(raw)['files']
    for path,pin in current_pins.items():
        if path==manifest_name: continue
        target=ROOT/path
        assert target.is_file()
        for part in (target,*target.parents):
            assert not part.is_symlink(),path
            if part==ROOT: break
        assert read_live(target)==rows[path]==pinned('HEAD',path,pin),path
        assert manifest[path]=={'bytes':pin['bytes'],'sha256':pin['sha256']},path
    return rows,current_pins


@head_validation_request(share_objects=True)
@live_request
def validate_registry_cycle_successor(prior_digest):
    e=EXPECTED
    assert prior_digest==e['baseline']['auto_update_all.py']['sha256'],'wrong historical source'
    rows=immutable_source_evidence(ROOT,e,git,pinned)
    git('merge-base','--is-ancestor',e['candidate_commit'],'HEAD')
    aux=AUX_EXPECTED
    git('merge-base','--is-ancestor',e['candidate_commit'],aux['baseline_commit'])
    assert aux['baseline']['auto_update_all.py']==e['files']['auto_update_all.py']
    aux_rows=immutable_source_evidence(ROOT,aux,git,pinned)
    git('merge-base','--is-ancestor',aux['candidate_commit'],'HEAD')
    manifest_path=ROOT/'integrity_manifest.json'
    assert not manifest_path.is_symlink()
    raw=read_live(manifest_path)
    assert git('show','HEAD:integrity_manifest.json')==raw,'uncommitted manifest'
    manifest=json.loads(raw)['files']
    # Only the separately pinned auxiliary transition can replace the old source.
    live_rows={**rows,**aux_rows}
    live_pins={**e['files'],**aux['files']}
    path='auto_update_all.py'
    live_rows[path],live_pins[path]=scope_successor_evidence(
        ROOT,git,pinned,path,aux['files'][path],aux['candidate_commit'])
    publication_rows,publication_pins=publish_check_successor_evidence()
    live_rows.update(publication_rows)
    live_pins.update(publication_pins)
    for name,pin in live_pins.items():
        if name=='integrity_manifest.json': continue
        p=ROOT/name
        assert p.is_file(),name
        for part in (p,*p.parents):
            assert not part.is_symlink(),name
            if part==ROOT: break
        assert read_live(p)==live_rows[name],name
        assert pinned('HEAD',name,pin)==live_rows[name],name
        assert manifest[name]=={'bytes':pin['bytes'],'sha256':pin['sha256']},name
    name='execution/registry_cycle_successor_20261128.py'
    assert (ROOT/name).is_file() and not (ROOT/name).is_symlink()
    raw=(ROOT/name).read_bytes()
    assert git('show','HEAD:'+name)==raw,'uncommitted review source'
    assert manifest[name]=={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    return True

# Exact validation-only descendant; the scope and HTTP-budget pins above stay immutable.
def _integration_status_successor(previous, budget=None):
    from execution.event_category_copy_successor_20261206 import checked_manifest, current_file, manifest_entry, regular
    base = "26f40f73801569bd5a33146897e97b2642658197"
    tree = "b449138b75b4314b7a9958425537f1d5a22f5cad"
    runtime = "auto_update_all.py"
    test = "execution/tests/test_integration_result_status_20261214.py"
    manifest = "integrity_manifest.json"
    git("merge-base", "--is-ancestor", base, "HEAD")
    rows = [line.split() for line in git("log", "--ancestry-path", "--max-count=128",
            "--format=%H %T %P", base+"..HEAD").decode().splitlines()]
    matches = [row[0] for row in rows if row[1:] == [tree, base]]
    assert len(matches) == 1, "exact integration-status tree missing"
    candidate = matches[0]
    assert git("rev-list", "--parents", "-n1", candidate).decode().split() == [candidate, base]
    names = set(git("diff", "--name-only", "-z", "--no-renames", base, candidate).decode().split("\0"))
    assert names == {runtime, test, manifest, ""}
    parent = "22d31ffc6e3e8b84bcd203bbbc969245975f4a85"
    assert git("rev-parse", parent+"^").decode().strip() == candidate
    revised_tree = "fb996faeaf10e70adbbe9050ba04f9eea3b088f0"
    revisions = [row[0] for row in rows if row[1:] == [revised_tree, parent]]
    assert len(revisions) == 1, "exact collection summary validation missing"
    revision = revisions[0]
    assert set(git("diff", "--name-only", "-z", "--no-renames", parent, revision).decode().split("\0")) == names
    old, old_pin = regular(base, runtime)
    assert old == previous
    before = checked_manifest(regular(base, manifest)[0])
    functional = checked_manifest(regular(candidate, manifest)[0])
    live_raw = current_file(manifest)
    assert live_raw == regular("HEAD", manifest)[0]
    live = checked_manifest(live_raw)
    assert before["files"][runtime] == manifest_entry(old_pin)
    assert test not in before["files"] and not git("ls-tree", "-z", base, "--", test)
    before["generated_at"] = functional["generated_at"]
    for path in (runtime, test):
        raw, pin = regular(candidate, path)
        assert raw == regular(parent, path)[0]
        before["files"][path] = manifest_entry(pin)
    assert before == functional
    before = checked_manifest(regular(parent, manifest)[0])
    functional = checked_manifest(regular(revision, manifest)[0])
    before["generated_at"] = functional["generated_at"]
    boundary_parent = "1331128476267e3c646c3cc55bf6566312e38c16"
    boundary = "ce126b4002d754dc40e8686dfa0ef2a91ce3000e"
    boundary_tree = "b317c9ffa3b7b62d65ce3f4a36aa8603b47a42a8"
    assert [boundary, boundary_tree, boundary_parent] in rows
    assert git("rev-parse", boundary_parent+"^").decode().strip() == revision
    assert set(git("diff", "--name-only", "-z", "--no-renames", boundary_parent, boundary).decode().split("\0")) == names
    for path in (runtime, test):
        raw, pin = regular(revision, path)
        assert raw == regular(boundary_parent, path)[0], path
        before["files"][path] = manifest_entry(pin)
    assert before == functional
    before = checked_manifest(regular(boundary_parent, manifest)[0])
    functional = checked_manifest(regular(boundary, manifest)[0])
    metadata_parent = "f14c422ad40c7a2dd367b46ad244f4e8aa43de88"
    metadata_tree = "eabb4c2436e9721bbbb20a08fe566b374eb2525a"
    assert git("rev-parse", metadata_parent+"^").decode().strip() == boundary
    matches = [row[0] for row in rows if row[1:] == [metadata_tree, metadata_parent]]
    assert len(matches) == 1, "exact integration metadata validation missing"
    metadata_revision = matches[0]
    assert set(git("diff", "--name-only", "-z", "--no-renames", metadata_parent,
                   metadata_revision).decode().split("\0")) == names
    for path in (runtime, test):
        raw, pin = regular(boundary, path)
        assert raw == regular(metadata_parent, path)[0], path
        before["files"][path] = manifest_entry(pin)
    assert before == functional
    before = checked_manifest(regular(metadata_parent, manifest)[0])
    functional = checked_manifest(regular(metadata_revision, manifest)[0])
    reason_parent = "ee1397a212e0025d848aac9d5136d0be920734a4"
    reason_tree = "349094b01485315df9299eb250a130d72944309d"
    assert git("rev-parse", reason_parent+"^1").decode().strip() == "bc9cef0d4265b29550c7d50cee679191c9ea0fbd"
    assert git("rev-parse", reason_parent+"^2").decode().strip() == "9a9a269a6f4e97ee9b6ddf3125cbe1339325a5ce"
    matches = [row[0] for row in rows if row[1:] == [reason_tree, reason_parent]]
    assert len(matches) == 1, "exact collection failure reason revision missing"
    reason_revision = matches[0]
    producer = "auto_pipeline_runner.py"
    changed = git("diff", "--name-only", "-z", "--no-renames", reason_parent, reason_revision)
    assert set(changed.decode().split("\0")) == names | {producer}
    for path in (runtime, test):
        raw, pin = regular(metadata_revision, path)
        before["files"][path] = manifest_entry(pin)
        if path == runtime and budget:
            raw = _combine_attempt_budget(old, budget[runtime][0], raw)
        assert raw == regular(reason_parent, path)[0], path
    assert before == functional
    before = checked_manifest(regular(reason_parent, manifest)[0])
    functional = checked_manifest(regular(reason_revision, manifest)[0])
    direct_parent = "513c036a9e69cb2fe3e53a8ec1f40850160bd14a"
    direct_tree = "713bd5f126b409fda5e0aab9352b3102e093ffb8"
    assert git("rev-parse", direct_parent+"^").decode().strip() == reason_revision
    matches = [row[0] for row in rows if row[1:] == [direct_tree, direct_parent]]
    assert len(matches) == 1, "exact direct runner regression revision missing"
    direct_revision = matches[0]
    changed = git("diff", "--name-only", "-z", "--no-renames", direct_parent, direct_revision)
    assert set(changed.decode().split("\0")) == names
    for path in (runtime, test, producer):
        assert before["files"][path] == manifest_entry(regular(reason_parent, path)[1])
        raw, pin = regular(reason_revision, path)
        assert raw == regular(direct_parent, path)[0], path
        before["files"][path] = manifest_entry(pin)
    assert before == functional
    before = checked_manifest(regular(direct_parent, manifest)[0])
    functional = checked_manifest(regular(direct_revision, manifest)[0])
    approved = {}
    for path in (runtime, test, producer):
        assert before["files"][path] == manifest_entry(regular(direct_parent, path)[1])
        raw, pin = regular(direct_revision, path)
        assert raw == regular("HEAD", path)[0] == current_file(path), path
        assert live["files"][path] == manifest_entry(pin), path
        before["files"][path] = manifest_entry(pin)
        approved[path] = raw, pin
    assert before == functional
    return approved[runtime]

_BUDGET_AUTHORIZED = '274b4b230303f8e208675c97e5e246069093392a'
_BUDGET_BASE = '26f40f73801569bd5a33146897e97b2642658197'
_BUDGET_PINS = {
    'auto_update_all.py': {'blob': '6d858815c9f99a833f4ff1de200adfd37d0ce20c', 'bytes': 80870, 'sha256': '5becbe06fa80172ef01a8382042e04aa090ac3321645ddaf881de95e64d3fb7a'},
    'static_data_publish_gate.py': {'blob': '8b7abc9c146637e8fbe4c693949f21511a26b889', 'bytes': 16925, 'sha256': 'f8be0a01c044c5c91ca18c7c3d9e11fe89939776f990cbef3bef892b4b85018d'},
    'supplementary_discovery.py': {'blob': '159f6db9e5390cfe208087e238f85bf7123c78b8', 'bytes': 11521, 'sha256': '8267c80b4510a1b67c15f7c7272fc3ad8f43bdd6b5a7fe171ce3c2ac05f817de'},
}


def _aux_attempt_budget_scope():
    from execution.event_category_copy_successor_20261206 import checked_manifest, current_file, manifest_entry, regular
    from subprocess import CalledProcessError
    try:
        git('merge-base', '--is-ancestor', _BUDGET_AUTHORIZED, 'HEAD')
    except CalledProcessError as exc:
        if exc.returncode == 1:
            return {}
        raise
    assert git('rev-list','--parents','-n','1',_BUDGET_AUTHORIZED).decode().split()==[_BUDGET_AUTHORIZED,_BUDGET_BASE]
    runtime='auto_update_all.py'
    rows={}
    manifest=checked_manifest(current_file('integrity_manifest.json'))['files']
    for path,pin in _BUDGET_PINS.items():
        raw=pinned(_BUDGET_AUTHORIZED,path,pin)
        if path!=runtime:
            assert raw==pinned('HEAD',path,pin)==current_file(path),path
            assert manifest[path]==manifest_entry(pin),path
        rows[path]=raw,pin
    return rows


def _combine_attempt_budget(baseline, budget, status):
    # Only merge the uniquely matching approved env stanza. The rest of each
    # approved source, including the status parser and HTTP clamps, is exact.
    old=b"        aux_env=os.environ.copy(); aux_env['TCG_HTTP_TIMEOUT']=str(max(5,min(60,int(timeout_s*0.45)))); proc=_run_managed_process([sys.executable,'-c',code],cwd=str(ROOT),timeout=timeout_s,env=aux_env)\n"
    new=(b"        aux_env=os.environ.copy()\n"
         b"        aux_env['TCG_AUX_ATTEMPT_SECONDS']=str(timeout_s)\n"
         b"        aux_env['TCG_HTTP_TIMEOUT']=str(max(5,min(60,int(timeout_s*0.45))))\n"
         b"        proc=_run_managed_process([sys.executable,'-c',code],cwd=str(ROOT),timeout=timeout_s,env=aux_env)\n")
    assert baseline.count(old)==1 and status.count(old)==1
    assert baseline.replace(old,new)==budget,"unexpected auxiliary-budget source delta"
    return status.replace(old,new)
