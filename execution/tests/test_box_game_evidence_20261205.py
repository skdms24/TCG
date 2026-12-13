"""Game-scoped market evidence for the BOX knowledge tab and counters."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("node"), "Node.js required")
class BoxGameEvidenceTests(unittest.TestCase):
    def test_game_collisions_cannot_borrow_recent_box_evidence(self):
        src = (ROOT / "box_knowledge_stats.js").read_text(encoding="utf-8")

        def section(start, end):
            first = src.index(start)
            return src[first:src.index(end, first)]

        functions = "\n".join((
            section("function getCatalog(", "async function loadMarket("),
            section("function marketGame(", "function ensureGameToolbar("),
            section("function gameMatches(", "function populateGameFilter("),
            section("function passesTab(", "function applyTabFilter("),
            section("async function refreshStatsOnly(", "function freshnessPoints("),
        ))
        code = r"""
const assert=require('node:assert/strict');
const pokemon={game:'Pokémon',country:'KR',name:'Shared'};
const pirate={game:'ONE PIECE',country:'KR',name:'Shared'};
const missing={country:'KR',name:'Shared'};
const COUNTRY_BOX_DATA=[
 pokemon,pirate,
 {game:'Pokémon',country:'CN-S',name:'Shared'},
 {game:'Pokémon',country:'CN-T',name:'Shared'},
 {game:'Pokémon',country:'KR',name:'Unambiguous'},
 {game:'Pokémon',country:'KR',name:'Malformed game'}
];
const priced=row=>Number.isInteger(row?.amount);
const validImage=()=>false,ensureUi=()=>true,countryLabel=c=>c,gameLabel=g=>g;
const countryMatches=(s,c)=>s==='ALL'||s===c||(s==='CN'&&['CN-S','CN-T'].includes(c));
let country='KR',activeTab='TRADING',selectedGame='ALL';
const currentCountry=()=>country;
const nodes=new Map();
const $=id=>{if(!nodes.has(id))nodes.set(id,{});return nodes.get(id)};
const marketCache={entries:{}};
"""
        fixtures = r"""
const date=new Date();
const stamp=[date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),
             String(date.getDate()).padStart(2,'0')].join('-');
const good={amount:45000,source:'https://example.com/box',
            link_status:'정상',source_date:stamp};
const pokemonListing={...good,game:'Pokémon'};
const oneListing={'KR|Shared|BOX':pokemonListing};
let trading=marketTradingSet(oneListing);
assert.equal(passesTab(pokemon,trading),true);
assert.equal(passesTab(pirate,trading),false);
assert.equal(passesTab(missing,trading),false);
assert.equal(marketTradingSet({'KR|Shared|BOX':good}).size,0);
assert.equal(marketTradingSet({'KR|Unambiguous|BOX':good}).size,1);
assert.equal(marketTradingSet({'KR|Malformed game|BOX':{...good,game:true}}).size,0);
assert.equal(marketTradingSet({'KR|Shared|HIT':pokemonListing}).size,0);
// A Chinese display tab may group two editions, but the evidence never does.
trading=marketTradingSet({'CN-S|Shared|BOX':pokemonListing});
assert.equal(passesTab(COUNTRY_BOX_DATA[2],trading),true);
assert.equal(passesTab(COUNTRY_BOX_DATA[3],trading),false);
(async()=>{
 marketCache.entries=oneListing;
 selectedGame='ONE PIECE';
 await refreshStatsOnly();
 assert.equal($('boxStatTrading').textContent,'0개');
 selectedGame='Pokémon';
 await refreshStatsOnly();
 assert.equal($('boxStatTrading').textContent,'1개');
 selectedGame='ALL';
 marketCache.entries={...oneListing,'KR| shared |BOX':{...good,game:'ONE PIECE'}};
 await refreshStatsOnly();
 assert.equal($('boxStatTrading').textContent,'2개');
 country='CN';
 marketCache.entries={'CN-S|Shared|BOX':pokemonListing,'CN-T|Shared|BOX':pokemonListing};
 await refreshStatsOnly();
 assert.equal($('boxStatTrading').textContent,'2개');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        process = subprocess.run(
            ["node", "-e", code + functions + "\n" + fixtures],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
