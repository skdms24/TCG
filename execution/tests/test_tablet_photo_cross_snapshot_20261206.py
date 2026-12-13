"""Exercise the actual photo status renderer with bounded offline fixtures."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node required")
class TabletPhotoCrossSnapshotTests(unittest.TestCase):
    def test_single_summary_distinguishes_zero_from_incomplete_sources(self):
        script = (Path(__file__).resolve().parents[2] / "tablet_image_library_v1.js").read_text()
        renderer = script[script.index("  let crossInFlight=false;"):
                          script.index('  document.addEventListener("tcg-local-images-updated",autoCross);')]
        harness = """
const assert=require('node:assert/strict');
const API='/api/local-card-images';
const calls=[];
let value, nodes=[];
const bridgeOutput={
  replaceChildren(){nodes=[]},
  append(node){nodes.push(node)},
  set textContent(text){nodes=[{text}]}
};
const el=(tag,text,label)=>({tag,text,label,children:[],append(...items){this.children.push(...items)}});
async function getJson(url){calls.push(url);return {ok:true,summary:value}}
"""
        cases = """
(async()=>{
 const base={auto_linked:0,catalog_records_analyzed:205,local_files_present:1489,
             catalog_to_image_gaps:205,image_to_catalog_gaps:1489,source_errors:0,source_limit_reached:false};
 value=base;
 await autoCross();
 assert.deepEqual(calls,[API+'/cross-status']);
 assert.match(nodes[0].text,/자동 연결 0건/);
 assert.match(nodes[1].text,/205건.*1489장/);
 value={...base,source_errors:1};
 await autoCross();
 assert.match(nodes[0].text,/확인 보류/);
 assert.doesNotMatch(nodes[0].text,/자동 연결 0건/);
 value={...base,source_limit_reached:true};
 await autoCross();
 assert.match(nodes[0].text,/확인 보류/);
 value={...base,auto_linked:1,catalog_to_image_gaps:204,image_to_catalog_gaps:1488};
 await autoCross();
 assert.match(nodes[0].text,/코드 일치 연결 1건/);
 value={...base,auto_linked:1};
 await autoCross();
 assert.match(nodes[0].text,/집계/);
 assert.doesNotMatch(nodes[0].text,/코드 일치 연결/);
})().catch(err=>{console.error(err);process.exitCode=1});
"""
        result = subprocess.run(["node", "-e", harness + renderer + cases],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
