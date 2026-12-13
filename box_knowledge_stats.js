(()=>{
'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const normCountry=v=>['KR','JP','US','CN','CN-S','CN-T'].includes(v)?v:'ALL';
const countryMatches=(selected,actual)=>selected==='ALL'||selected===actual||(selected==='CN'&&['CN-S','CN-T'].includes(actual));
const countryLabel=v=>({KR:'한국판',JP:'일본판',US:'미국판',CN:'중국판','CN-S':'중국 간체','CN-T':'중국 번체'}[v]||'전체 국가');
const validImage=v=>/^https:\/\//i.test(String(v||''));
const priced=v=>{const d=String(v?.display||'').trim();return !!d&&!/가격 확인 중|확인 중|미정/.test(d)};
let activeTab='ALL';
let selectedGame='ALL';
let registryCache=[];
let marketCache={entries:{}};
let watchCache={items:[]};

function getCatalog(){try{return Array.isArray(COUNTRY_BOX_DATA)?COUNTRY_BOX_DATA:[]}catch(_){return []}}
async function loadMarket(){try{const r=await fetch('market_prices.json?_='+Date.now(),{cache:'no-store'});if(!r.ok)return {entries:{}};const d=await r.json();return d&&typeof d==='object'?d:{entries:{}}}catch(_){return {entries:{}}}}
async function loadWatch(){try{const r=await fetch('market_watch.json?_='+Date.now(),{cache:'no-store'});if(!r.ok)return {items:[]};const d=await r.json();return d&&Array.isArray(d.items)?d:{items:[]}}catch(_){return {items:[]}}}
async function loadRegistry(){try{const r=await fetch('tcg_game_registry.json?_='+Date.now(),{cache:'no-store'});if(!r.ok)return [];const d=await r.json();return Array.isArray(d?.games)?d.games.filter(x=>x&&x.capabilities?.market===true):[]}catch(_){return []}}
function currentCountry(){const active=document.querySelector('.box-kb-country.active');return normCountry(active?.dataset?.kbCountry||'ALL')}
function registryRow(value){return registryCache.find(x=>String(x?.canonical||'')===String(value||''))||null}
function gameLabel(value){if(value==='ALL')return '전체 게임';const row=registryRow(value);return String(row?.label_ko||row?.canonical||value||'게임')}
function marketGame(country,name,row={}){
 const direct=String(row?.game||'').trim();
 if(direct)return direct;
 // Names can overlap between games. A missing game is not identity evidence.
 let matched='';
 for(const candidate of getCatalog()){
  if(String(candidate?.country||'')!==String(country||'')||String(candidate?.name||'').trim().toLowerCase()!==String(name||'').trim().toLowerCase())continue;
  const game=String(candidate?.game||'').trim();
  if(!game||(matched&&matched!==game))return '';
  matched=game;
 }
 return matched;
}
function countryOfKey(k){return String(k||'').split('|')[0]||''}
function assetOfKey(k){return String(k||'').split('|')[2]||''}
function nameOfKey(k){return String(k||'').split('|')[1]||''}
function uniqueKey(c,n){return `${c}|${String(n||'').trim().toLowerCase()}`}
function hotKey(c,n,a){return `${String(c||'')}|${String(n||'').trim().toLowerCase()}|${String(a||'')}`}
function parseDate(v){
 const s=String(v||'').trim();
 if(!s||/최근 시장 발견|확인 중|미정|예정$/.test(s))return null;
 let m=s.match(/(20\d{2})\D+(\d{1,2})\D+(\d{1,2})/);
 if(!m)m=s.match(/(20\d{2})-(\d{1,2})-(\d{1,2})/);
 if(!m)return null;
 const year=Number(m[1]),month=Number(m[2]),day=Number(m[3]);
 if(month<1||month>12||day<1||day>31)return null;
 const d=new Date(year,month-1,day,0,0,0,0);
 return d.getFullYear()===year&&d.getMonth()===month-1&&d.getDate()===day?d:null;
}
function today0(){const d=new Date();return new Date(d.getFullYear(),d.getMonth(),d.getDate())}
function releaseState(row){
 // A market observation date is not a verified product release date.
 const d=parseDate(row?.release||row?.release_date);
 if(!d)return 'UNKNOWN';
 return d<=today0()?'RELEASED':'UPCOMING';
}
// A dated listing is a recent market signal, not proof of a completed trade.
const RECENT_MARKET_DAYS=14;
function healthyMarketSource(row){
 if(String(row?.link_status||'').trim()!=='정상')return false;
 try{
  const url=new URL(String(row?.source||''));
  return url.protocol==='https:'&&!url.username&&!url.password&&(!url.port||url.port==='443');
 }catch(_){return false}
}
function recentVerifiedMarketSignal(row){
 return priced(row)&&daysOld(row?.market_observed_at||row?.source_date)<=RECENT_MARKET_DAYS&&healthyMarketSource(row);
}
function boxEvidenceKey(country,name,game){
 if(typeof country!=='string'||!country.trim()||typeof name!=='string'||!name.trim()
    ||typeof game!=='string'||!game.trim())return null;
 return JSON.stringify([country,name.trim().toLowerCase(),game.trim()]);
}
function marketTradingSet(entries,accept=()=>true){
 const set=new Set();
 for(const [k,v] of Object.entries(entries||{})){
  if(assetOfKey(k)!=='BOX'||!recentVerifiedMarketSignal(v))continue;
  const country=countryOfKey(k),name=nameOfKey(k);
  if(v?.game!=null&&typeof v.game!=='string')continue;
  // A legacy row without a game can match only one unambiguous catalog game.
  const game=marketGame(country,name,v),key=boxEvidenceKey(country,name,game);
  if(key&&accept(country,game))set.add(key);
 }
 return set;
}

function ensureGameToolbar(){
 const section=$('box12section');const tabs=section?.querySelector('.box-kb-tabs');if(!section||!tabs)return null;
 let bar=$('boxKbFilterBar');
 if(!bar){
  bar=document.createElement('div');bar.id='boxKbFilterBar';bar.className='boxkb-filterbar';
  bar.innerHTML=`
   <div class="boxkb-filter-copy"><span class="boxkb-filter-kicker">빠른 필터</span><strong>게임을 먼저 고르세요</strong><small>선택한 게임에 맞춰 출시 · 거래 · 예정 BOX를 함께 정리합니다.</small></div>
   <label class="boxkb-game-filter"><span>🎴 게임</span><select id="boxKbGame" aria-label="BOX 지식베이스 게임 선택"><option value="ALL">전체 게임</option></select></label>
   <div id="boxKbFilterState" class="boxkb-filter-state" aria-live="polite">전체 게임 · 전체 국가</div>`;
  tabs.insertAdjacentElement('beforebegin',bar);
  bar.querySelector('#boxKbGame')?.addEventListener('change',e=>{selectedGame=String(e.target.value||'ALL');renderBoxKnowledgeSafe();applyTabFilter();refreshStatsOnly()});
 }
 return bar;
}
function ensureUi(){
 const count=$('boxKbCount');if(!count)return null;
 ensureGameToolbar();
 let panel=$('boxKnowledgeStats');
 if(!panel){
  panel=document.createElement('section');panel.id='boxKnowledgeStats';panel.className='boxkb-stats';
  panel.innerHTML=`
   <div class="boxkb-tabs" role="tablist" aria-label="BOX 제품 상태">
    <button type="button" class="boxkb-tab active" data-box-tab="ALL"><span>📚</span><b>전체 자료</b><small>출시일 미확인 포함</small></button>
    <button type="button" class="boxkb-tab" data-box-tab="RELEASED"><span>📦</span><b>출시됨</b><small>지금까지 출시</small></button>
    <button type="button" class="boxkb-tab" data-box-tab="TRADING"><span>💹</span><b>최근 시세</b><small>14일 내 출처 확인</small></button>
    <button type="button" class="boxkb-tab" data-box-tab="UPCOMING"><span>🗓️</span><b>출시 예정</b><small>앞으로 출시</small></button>
   </div>
   <div class="boxkb-stat-grid">
    <article><span>📚 누적 출시</span><strong id="boxStatReleased">-</strong><small>오늘까지 출시일 확인</small></article>
    <article><span>💹 최근 시세</span><strong id="boxStatTrading">-</strong><small>14일 내 확인된 가격 신호</small></article>
    <article><span>🗓️ 출시 예정</span><strong id="boxStatUpcoming">-</strong><small>오늘 이후 공식 출시일</small></article>
    <article><span>🖼️ 이미지 확보</span><strong id="boxStatImages">-</strong><small>HTTPS 상품 이미지</small></article>
   </div>
   <div id="boxStatNote" class="boxkb-stat-note">기본 등록 목록은 참고자료이며 시장 전체 수량을 뜻하지 않습니다.</div>`;
  count.insertAdjacentElement('afterend',panel);
  panel.querySelectorAll('[data-box-tab]').forEach(btn=>btn.addEventListener('click',()=>{activeTab=btn.dataset.boxTab;panel.querySelectorAll('[data-box-tab]').forEach(x=>x.classList.toggle('active',x===btn));applyTabFilter();refreshStatsOnly()}));
 }
 return panel;
}

function catalogRowsForCountry(){const country=currentCountry();return getCatalog().filter(x=>countryMatches(country,x.country))}
function gameMatches(row){return selectedGame==='ALL'||String(row?.game||'')===selectedGame}
function populateGameFilter(){
 const select=$('boxKbGame');if(!select)return;
 const previous=selectedGame;
 const groups=[
  ['핵심 TCG',registryCache.filter(x=>x.state==='core')],
  ['확장 수집 활성',registryCache.filter(x=>x.state==='promoted')],
  ['WATCH · 수집 관찰',registryCache.filter(x=>x.state==='watch')]
 ];
 select.innerHTML='<option value="ALL">🌐 전체 게임</option>'+groups.filter(([,rows])=>rows.length).map(([label,rows])=>`<optgroup label="${esc(label)}">${rows.map(x=>`<option value="${esc(x.canonical||'')}">${esc(x.label_ko||x.canonical||x.id||'')}</option>`).join('')}</optgroup>`).join('');
 const values=new Set([...select.options].map(x=>x.value));selectedGame=values.has(previous)?previous:'ALL';select.value=selectedGame;
 updateBoxFilterState();
}
function updateBoxFilterState(){
 const state=$('boxKbFilterState');if(!state)return;
 const country=currentCountry(),label=countryLabel(country);
 state.textContent=`${gameLabel(selectedGame)} · ${label}`;
}
function renderBoxKnowledgeSafe(){try{if(typeof window.renderBoxKnowledge==='function')window.renderBoxKnowledge()}catch(_){}}
function passesTab(row,trading){if(activeTab==='ALL')return true;if(activeTab==='TRADING'){const key=boxEvidenceKey(row.country,row.name,row.game);return key!==null&&trading.has(key)}const state=releaseState(row);return activeTab==='UPCOMING'?state==='UPCOMING':state==='RELEASED'}
function applyTabFilter(){
 const list=$('box12');if(!list)return;
 const rows=catalogRowsForCountry();const trading=marketTradingSet(marketCache.entries||{});const kids=[...list.querySelectorAll('.box-kb-card')];
 let shown=0;
 kids.forEach((el,i)=>{const row=rows[i];const ok=!!row&&gameMatches(row)&&passesTab(row,trading);el.style.display=ok?'':'none';if(ok)shown++;});
 const country=currentCountry();const label=countryLabel(country);
 const tabLabel=activeTab==='ALL'?'전체 자료 (출시일 미확인 포함)':activeTab==='RELEASED'?'지금까지 출시':activeTab==='TRADING'?'최근 14일 시세 확인':'앞으로 출시 예정';
 const count=$('boxKbCount');if(count)count.textContent=`📦 ${gameLabel(selectedGame)} · ${label} · ${tabLabel} ${shown}개`;
 updateBoxFilterState();
 if(shown===0&&!list.querySelector('.boxkb-tab-empty')){
  const d=document.createElement('div');d.className='boxkb-tab-empty';
  d.innerHTML='<div class="boxkb-empty-icon">📭</div><b>이 조건에서 확인된 BOX가 아직 없습니다.</b><span>다른 상태를 선택하거나 전체 게임·전체 국가로 넓혀 보세요.</span><div class="boxkb-empty-actions"><button type="button" data-box-empty="all-game">전체 게임 보기</button><button type="button" data-box-empty="all-country">전체 국가 보기</button></div>';
  d.querySelector('[data-box-empty="all-game"]')?.addEventListener('click',()=>{selectedGame='ALL';const sel=$('boxKbGame');if(sel)sel.value='ALL';renderBoxKnowledgeSafe();applyTabFilter();refreshStatsOnly()});
  d.querySelector('[data-box-empty="all-country"]')?.addEventListener('click',()=>{document.querySelector('.box-kb-country[data-kb-country="ALL"]')?.click()});
  list.appendChild(d);
 }
 const empty=list.querySelector('.boxkb-tab-empty');if(empty)empty.style.display=shown?'none':'grid';
}
async function refreshStatsOnly(){
 if(!ensureUi())return;
 const country=currentCountry();const catalog=getCatalog();const entries=marketCache.entries||{};const inCountry=c=>countryMatches(country,c);
 const released=new Set(),upcoming=new Set(),images=new Set(),base=new Set();
 const trading=marketTradingSet(entries,(c,game)=>inCountry(c)&&(selectedGame==='ALL'||game===selectedGame));
 for(const x of catalog){const c=x.country||'';if(!inCountry(c)||!gameMatches(x))continue;const k=uniqueKey(c,x.name);base.add(k);const st=releaseState(x);if(st==='RELEASED')released.add(k);if(st==='UPCOMING')upcoming.add(k);if(validImage(x.boxImage))images.add(k);}
 for(const [key,v] of Object.entries(entries)){if(assetOfKey(key)!=='BOX')continue;const c=countryOfKey(key);if(!inCountry(c)||!gameMatches(v))continue;const k=uniqueKey(c,nameOfKey(key));const st=releaseState(v);if(st==='RELEASED')released.add(k);if(st==='UPCOMING')upcoming.add(k);if(validImage(v?.image_url))images.add(k);}
 $('boxStatReleased').textContent=`${released.size}개`;$('boxStatTrading').textContent=`${trading.size}개`;$('boxStatUpcoming').textContent=`${upcoming.size}개`;$('boxStatImages').textContent=`${images.size}개`;
 const label=countryLabel(country);const labelGame=gameLabel(selectedGame);const note=$('boxStatNote');if(note)note.textContent=`${labelGame} · ${label} 기준 · 출시/예정은 확인된 출시일로 구분하고 최근 시세는 최근 14일 내 관측일·HTTPS 원문·정상 링크를 확인한 BOX만 집계합니다. 현재 확인 가능한 기본 목록 ${base.size}개.`;
}

function daysOld(value){
 // Market observations must be an entire canonical day, never a date-like
 // substring in an unverified provider message or a malformed timestamp.
 const source=String(value||'').trim();
 if(!/^20\d{2}-\d{2}-\d{2}$/.test(source))return 9999;
 const d=parseDate(source),today=today0();
 // Future or malformed observations cannot earn fresh-market ranking points.
 if(!d||d.getTime()>today.getTime())return 9999;
 return Math.floor((today.getTime()-d.getTime())/86400000);
}
function freshnessPoints(value){const days=daysOld(value);return days===0?40:days===1?36:days<=3?30:days<=7?20:days<=30?10:2}
function reviewedCompletedSaleCount(row){
 // `row?.transactions` and `row?.kind` are human-readable descriptions,
 // not sale proof. Never credit textual '100건 체결' or repeated claims.
 const description=String(row?.transactions||'')+' '+String(row?.kind||'');
 void description;
 if(!row||row.verification_status!=='verified'||row.review_status!=='manual_verified'
    ||typeof row.identity_key!=='string'||!row.identity_key.trim()
    ||!Array.isArray(row.verified_sales)||row.verified_sales.length>100)return 0;
 const seen=new Set();
 for(const sale of row.verified_sales){
  if(!sale||typeof sale!=='object'||Array.isArray(sale))continue;
  if(sale.evidence_type!=='completed_sale'||sale.transaction_finality!=='sold'
     ||sale.verification_status!=='verified'||sale.review_status!=='manual_verified'
     ||sale.review_method!=='source_page_crosscheck')continue;
  if(sale.identity_key!==row.identity_key||!['KRW','JPY','USD','EUR'].includes(sale.currency))continue;
  if(typeof sale.price!=='number'||!Number.isFinite(sale.price)||sale.price<=0)continue;
  if(typeof sale.sale_id!=='string'||!sale.sale_id.trim()||sale.sale_id.length>160
     ||seen.has(sale.sale_id))continue;
  // A current listing observation cannot make an old sale recent.
  if(daysOld(sale.source_date)>RECENT_MARKET_DAYS)continue;
  try{
   const u=new URL(String(sale.source||''));
   // A seller-controlled HTTPS page is not proof of an eBay completed sale.
   // Bind each unique sale_id to the exact marketplace item number (backend
   // market_price_context_v433 applies the same source-path requirement).
   if(u.protocol!=='https:'||u.username||u.password||(u.port&&u.port!=='443')
      ||!['ebay.com','www.ebay.com','ebay.co.jp','www.ebay.co.jp'].includes(u.hostname.toLowerCase()))continue;
   const listing=/^\/itm\/(?:[^/]+\/)?([0-9]{9,14})\/?$/.exec(u.pathname);
   if(!listing||sale.sale_id!=='ebay:'+listing[1])continue;
  }catch(_){continue}
  seen.add(sale.sale_id);
 }
 return seen.size;
}
function evidencePoints(row){
 // Positive activity points are allowed only for independently reviewed sales.
 return Math.min(30,reviewedCompletedSaleCount(row)*2);
}
function watchMatch(region,name,asset,game){
 // An overlapping display name is not proof that two boxes are the same
 // product/pack configuration. Never borrow another product's sale status.
 const rows=Array.isArray(watchCache.items)?watchCache.items:[];
 if(typeof game!=='string'||!game.trim())return null;
 return rows.find(x=>typeof x?.game==='string'&&x.game.trim()===game.trim()&&hotKey(x.region,x.name,x.asset)===hotKey(region,name,asset))||null;
}
function watchPoints(row){
 if(!row)return 0;
 // "판매·출시 확인 중" and partial/unconfirmed claims are not verified sales.
 const status=String(row.sale_status||'').trim();
 // This is an activity observation, not a completed-sale proof.
 const age=daysOld(row?.market_observed_at||row?.source_date);
 if(age>RECENT_MARKET_DAYS||!healthyMarketSource(row))return 0;
 return (/^(?:거래중|판매중)$/.test(status)?12:0)+(age<=7?8:5);
}
function linkPoints(row){return String(row?.link_status||'').trim()==='정상'?5:0}
function hotRows(asset){
 const entries=marketCache.entries||{};
 const selected=document.getElementById('analysisGame')?.value||'ALL';
 const country=document.getElementById('analysisCountry')?.value||'ALL';
 return Object.entries(entries).filter(([key,row])=>{
  if(assetOfKey(key)!==asset||!recentVerifiedMarketSignal(row))return false;
  const region=countryOfKey(key),name=nameOfKey(key),game=marketGame(region,name,row);
  return (country==='ALL'||region===country||(country==='CN'&&['CN-S','CN-T'].includes(region)))&&(selected==='ALL'||game===selected);
 }).map(([key,row])=>{
   const region=countryOfKey(key),name=nameOfKey(key),watch=watchMatch(region,name,asset,marketGame(region,name,row));
   const fresh=freshnessPoints(row?.market_observed_at||row?.source_date),evidence=evidencePoints(row),watchScore=watchPoints(watch),link=linkPoints(row);
   const score=Math.min(100,fresh+evidence+watchScore+link);
   const reasons=[];
   if(fresh>=30)reasons.push('최근 시세');
   if(evidence>0)reasons.push('검증 완료거래 '+(evidence/2)+'건');
   if(watchScore>=12)reasons.push('판매상태 신호');
   if(link===5)reasons.push('출처 정상');
   return {region,name,asset,row,watch,score,reasons,game:marketGame(region,name,row)};
 }).sort((a,b)=>b.score-a.score||daysOld(a.row?.market_observed_at||a.row?.source_date)-daysOld(b.row?.market_observed_at||b.row?.source_date)||a.name.localeCompare(b.name,'ko')).slice(0,5);
}
function ensureHotUi(){
 const section=$('v14section');if(!section)return null;
 let panel=$('hotMarketSignals');
 if(panel)return panel;
 panel=document.createElement('section');panel.id='hotMarketSignals';panel.className='hot-market-signals';
 panel.innerHTML='<div class="hot-market-head"><div><span class="hot-market-kicker">LIVE SIGNAL</span><strong>🔥 최근 시장 활동</strong><small>가격 상승률 순위가 아니라 최근 수집일·검증된 완료거래·판매 상태·출처 상태를 구분해 합산합니다.</small></div><span class="hot-market-badge">구매추천 아님</span></div><div id="hotMarketMeta" class="hot-market-meta"></div><div id="hotMarketGrid" class="hot-market-grid"></div>';
 const anchor=section.querySelector('#learningKey')||section.querySelector('.analysis-count')||null;
 if(anchor)section.insertBefore(panel,anchor);else section.appendChild(panel);
 return panel;
}
function hotColumn(asset,label){
 const wrap=document.createElement('div');wrap.className='hot-market-column';
 const head=document.createElement('b');head.className='hot-market-column-title';head.textContent=label;wrap.appendChild(head);
 const rows=hotRows(asset);
 if(!rows.length){const empty=document.createElement('div');empty.className='hot-market-empty';empty.textContent=`${gameLabel(document.getElementById('analysisGame')?.value||'ALL')}에서 현재 검증된 ${asset==='BOX'?'BOX':'카드'} 시장 신호가 없습니다.`;wrap.appendChild(empty);return wrap}
 rows.forEach((item,index)=>{
  const card=document.createElement('div');card.className='hot-market-item';
  const line=document.createElement('div');line.className='hot-market-item-title';line.textContent=`${index+1}위 · ${item.region} · ${item.name}`;
  const detail=document.createElement('div');detail.className='muted';detail.textContent=`HOT ${item.score} · ${item.row.display||'가격 확인 중'} · ${item.reasons.join(' · ')||'수집 신호'}`;
  card.append(line,detail);
  const quote=String(item.row.display||'');
  if(/[¥$€]/.test(quote)){
    const krw=typeof window.tcgMarketFx?.format==='function'?window.tcgMarketFx.format(quote):'';
    const converted=document.createElement('div');converted.className='muted';
    if(krw)converted.innerHTML=krw;else converted.textContent='원화 환산 대기 · 최신 환율 확인 필요';
    card.appendChild(converted);
  }
  const url=String(item.row.source||'');if(/^https:\/\//i.test(url)){const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.textContent='시장 근거 보기';a.style.fontSize='11px';a.style.fontWeight='700';card.appendChild(a)}
  wrap.appendChild(card);
 });
 return wrap;
}
function renderHot(){
 const panel=ensureHotUi();if(!panel)return;
 const grid=$('hotMarketGrid');if(!grid)return;grid.replaceChildren(hotColumn('BOX','📦 HOT BOX'),hotColumn('HIT','🎴 HOT 카드'));
 const updated=String(marketCache.updated_at||'').replace('T',' ').replace('+00:00',' UTC');
 const meta=$('hotMarketMeta');if(meta){const g=document.getElementById('analysisGame')?.value||'ALL',c=document.getElementById('analysisCountry')?.value||'ALL';meta.textContent=`${gameLabel(g)} · ${c==='ALL'?'전체 국가':c} · 시장자료 ${updated||'확인 중'} · HOT 점수는 구매추천이 아니라 활동 신호입니다.`;}
}
function syncAnalysisAssetMode(){
 const control=$('analysisAsset');if(!control)return;
 const value=String(control.value||'ALL');
 if(value==='BOX'||value==='HIT'){
  try{selectedCatalogMode=value}catch(_){}
 }
}
function hookAnalysisAsset(){
 const control=$('analysisAsset');if(!control||control.dataset.hotModeHook==='1')return;
 control.dataset.hotModeHook='1';
 control.addEventListener('change',syncAnalysisAssetMode);
 ['analysisAsset','analysisGame','analysisCountry','analysisSort'].forEach(id=>{
  const el=$(id);if(!el||el.dataset.boxHitModernHook==='1')return;el.dataset.boxHitModernHook='1';
  el.addEventListener('change',()=>{syncAnalysisAssetMode();renderHot();setTimeout(renderExpandedAnalysisFallback,0)});
 });
 syncAnalysisAssetMode();
}
function expandedAnalysisRows(){
 const selected=$('analysisGame')?.value||'ALL',country=$('analysisCountry')?.value||'ALL',asset=$('analysisAsset')?.value||'ALL',query=String($('analysisQuery')?.value||'').trim().toLowerCase();
 const groups=new Map();
 const groupFor=(region,name,kind)=>{
  const key=hotKey(region,name,kind);
  if(!groups.has(key))groups.set(key,{key,region,name,asset:kind,prices:[],games:new Set()});
  return groups.get(key);
 };
 for(const [key,price] of Object.entries(marketCache.entries||{})){
  if(!price||typeof price!=='object'||Array.isArray(price))continue;
  const [region,name,kind]=String(key).split('|'),group=groupFor(region,name,kind),game=marketGame(region,name,price);
  group.prices.push({key,price,game});if(game)group.games.add(game);
 }
 for(const watch of Array.isArray(watchCache.items)?watchCache.items:[]){
  if(!watch||typeof watch.game!=='string'||!watch.game.trim()
     ||typeof watch.region!=='string'||typeof watch.name!=='string'||typeof watch.asset!=='string')continue;
  groupFor(watch.region,watch.name,watch.asset).games.add(watch.game.trim());
 }
 return [...groups.values()].flatMap(group=>{
  const {key,region,name,asset:kind}=group;
  const rows=[...group.games].map(game=>{
   const prices=group.prices.filter(item=>item.game===game),matched=prices.length===1?prices[0]:null;
   return {key:matched?.key||key,region,name,asset:kind,price:matched?.price||{},watch:watchMatch(region,name,kind,game)||{},game};
  });
  // Unknown-price identity stays separate; a WATCH game cannot certify it.
  for(const item of group.prices)if(!item.game)rows.push({key:item.key,region,name,asset:kind,price:item.price,watch:{},game:''});
  return rows;
 }).filter(x=>(asset==='ALL'||x.asset===asset)&&(country==='ALL'||x.region===country||(country==='CN'&&['CN-S','CN-T'].includes(x.region)))&&(selected==='ALL'||x.game===selected))
 .filter(x=>!query||[x.name,x.price.card_name,x.price.product_name,x.watch.native,x.game,gameLabel(x.game)].filter(Boolean).join(' ').toLowerCase().includes(query))
 .sort((a,b)=>String(b.price.source_date||b.watch.release_date||'').localeCompare(String(a.price.source_date||a.watch.release_date||''))).slice(0,40);
}
function renderExpandedAnalysisFallback(){
 const list=$('countryAnalysisList'),count=$('analysisCount');if(!list||!count)return;
 const current=String(count.textContent||'');
 if(!/검색 결과 0건/.test(current)&&!list.querySelector('.analysis-empty'))return;
 const selected=$('analysisGame')?.value||'ALL',rows=expandedAnalysisRows();
 if(rows.length){
  count.textContent=`🔎 확장 시장자료 ${rows.length}건 · ${gameLabel(selected)} · COUNTRY_BOX_DATA 외 확장 수집 결과`;
  list.innerHTML=rows.map((x,i)=>{
   const display=String(x.price.display||x.watch.official_price||'가격 확인 중'),source=String(x.price.source||x.watch.source||''),status=priced(x.price)?'✅ 가격 확인':'🕒 가격 검증 중';
   return `<article class="analysis-box analysis-market-fallback"><div class="analysis-head"><div class="analysis-title"><span class="analysis-rank">${i+1}</span>${x.asset==='BOX'?'📦':'🎴'} ${esc(x.name)}<span class="analysis-native">${esc(gameLabel(x.game))}</span></div><div class="analysis-sub">${esc(x.region)} · ${status}</div></div><div class="analysis-parts"><div class="analysis-part"><h4>💹 현재 확인값</h4><div class="analysis-value">${esc(display)}</div></div><div class="analysis-part"><h4>🧾 수집 상태</h4><div class="analysis-value">${esc(x.price.kind||x.watch.sale_status||'시장 교차검증 중')}</div><div class="analysis-text">${esc(x.price.transactions||'검증 가능한 공개 근거를 수집 중입니다.')}</div></div></div>${/^https:\/\//i.test(source)?`<a class="analysis-source" href="${esc(source)}" target="_blank" rel="noopener noreferrer">시장 근거 보기</a>`:''}</article>`;
  }).join('');
  return;
 }
 const selectedText=gameLabel(selected);
 list.innerHTML=`<div class="analysis-empty analysis-empty-modern"><span class="analysis-empty-icon">🔎</span><b>${esc(selectedText)}의 검증 자료가 아직 없습니다.</b><span>고장이 아니라 현재 필터에 맞는 출시/시장 교차검증 자료가 0건입니다. 전체 게임으로 넓히거나 전체 자료 수집을 실행하세요.</span><div class="analysis-empty-actions"><button type="button" data-analysis-empty="all">전체 게임 보기</button><button type="button" data-analysis-empty="collect">전체 자료 수집</button></div></div>`;
 list.querySelector('[data-analysis-empty="all"]')?.addEventListener('click',()=>{const game=$('analysisGame');if(game){game.value='ALL';game.dispatchEvent(new Event('change',{bubbles:true}))}});
 list.querySelector('[data-analysis-empty="collect"]')?.addEventListener('click',()=>{$('siteUpdateAll')?.click()});
}
function decorateTargetSections(){
 const box=$('box12section'),analysis=$('v14section');box?.classList.add('tcg-modern-section','tcg-box-knowledge-modern');analysis?.classList.add('tcg-modern-section','tcg-box-hit-modern');
 const boxTitle=box?.querySelector(':scope > h3'),boxHelp=box?.querySelector(':scope > .muted');
 if(boxTitle)boxTitle.textContent='📦 BOX 지식베이스';
 if(boxHelp)boxHelp.textContent='게임을 먼저 고른 뒤 국가와 상태를 선택하면 출시 BOX · 현재 거래 · 출시 예정 정보를 한 화면에서 확인할 수 있습니다.';
 const analysisTitle=analysis?.querySelector(':scope > h3'),analysisHelp=analysis?.querySelector(':scope > .muted');
 if(analysisTitle)analysisTitle.textContent='⭐ BOX · HIT 시장 분석';
 if(analysisHelp)analysisHelp.textContent='게임 · 국가 · 대상을 선택하면 같은 조건으로 HOT 신호와 BOX/HIT 결과를 함께 보여줍니다. 검증자료가 없으면 0건 이유를 구분해 표시합니다.';
 analysis?.querySelector('.analysis-controls')?.classList.add('tcg-modern-filter-grid');
 const q=$('analysisQuery');q?.classList.add('tcg-modern-search');
 const primary=$('analysisSearchBtn'),clear=$('analysisClearBtn');primary?.classList.add('tcg-modern-primary');clear?.classList.add('tcg-modern-secondary');
}

async function refresh(){
 decorateTargetSections();ensureUi();hookAnalysisAsset();
 [marketCache,watchCache,registryCache]=await Promise.all([loadMarket(),loadWatch(),loadRegistry()]);
 populateGameFilter();await refreshStatsOnly();applyTabFilter();renderHot();
}

// 기존 renderBoxKnowledge 실행 뒤 탭 필터를 다시 적용한다.
const hookRender=()=>{try{
 if(typeof window.renderBoxKnowledge==='function'&&!window.renderBoxKnowledge.__boxTabsHooked){const orig=window.renderBoxKnowledge;const wrapped=function(...args){const r=orig.apply(this,args);applyTabFilter();refreshStatsOnly();return r};wrapped.__boxTabsHooked=true;window.renderBoxKnowledge=wrapped}
 if(typeof window.renderCountryAnalysis==='function'&&!window.renderCountryAnalysis.__expandedFallbackHooked){const origA=window.renderCountryAnalysis;const wrappedA=function(...args){const r=origA.apply(this,args);setTimeout(()=>{renderExpandedAnalysisFallback();renderHot()},0);return r};wrappedA.__expandedFallbackHooked=true;window.renderCountryAnalysis=wrappedA}
}catch(_){}};
window.addEventListener('tcg-market-catalog-expanded',()=>setTimeout(refresh,80));
document.addEventListener('click',e=>{
 const t=e.target?.closest?.('.box-kb-country');
 const section=$('box12section');
 if(!t||!section?.contains(t))return;
 updateBoxFilterState();applyTabFilter();refreshStatsOnly();
});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>setTimeout(()=>{hookRender();refresh()},550));else setTimeout(()=>{hookRender();refresh()},550);
setInterval(()=>{if(!document.hidden)refresh()},60000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});window.refreshBoxKnowledgeStats=refresh;window.addEventListener('tcg-fx-updated',renderHot);
})();

/* V599 independent official product-spec lens; deliberately NOT wired to market prices. */
;(()=>{
"use strict";
const URL_FILE="tcg_official_product_catalog_v599.json";
const TRUSTED={"ONE PIECE":"onepiece-cardgame.kr","GUNDAM CARD GAME":"gundam-gcg.com","Digimon Card Game":"digimoncard.com","Star Wars: Unlimited":"starwarsunlimited.com"};
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let rows=[],last="";
function trusted(p){
 if(!p||!["BOX","PRERELEASE_BOX","BOOSTER_PACK"].includes(p.product_type)||!["KR","JP","US"].includes(p.country)||!p.name||!p.set_code)return false;
 try{const u=new URL(p.source),h=TRUSTED[p.game];return Boolean(h&&u.protocol==="https:"&&!u.username&&!u.password&&(!u.port||u.port==="443")&&(u.hostname===h||u.hostname.endsWith("."+h)))}catch(_){return false}
}
function render(){
 const parent=document.getElementById("boxKnowledgeStats");if(!parent)return;
 let box=document.getElementById("boxOfficialCatalog");
 if(!box){box=document.createElement("details");box.id="boxOfficialCatalog";box.className="boxkb-official";parent.appendChild(box)}
 const game=document.getElementById("boxKbGame")?.value||"ALL";
 const country=document.querySelector(".box-kb-country.active")?.dataset.kbCountry||"ALL";
 const key=game+"|"+country+"|"+rows.length;
 if(key===last)return;last=key;
 const chosen=rows.filter(p=>(game==="ALL"||p.game===game)&&(country==="ALL"||p.country===country))
  .sort((a,b)=>String(b.release_date||b.set_release_date||"").localeCompare(String(a.release_date||a.set_release_date||"")));
 const labels={BOX:"📦 미개봉 BOX",PRERELEASE_BOX:"📦 프리릴리즈 BOX",BOOSTER_PACK:"🃏 부스터팩"};
 const cards=chosen.slice(0,40).map(p=>{
  const date=p.release_date?"발매 "+p.release_date:p.set_release_date?"세트 발매 "+p.set_release_date+" · BOX 발매일 미확인":"발매일 미확인";
  const specs=[p.packs_per_box?"BOX "+p.packs_per_box+"팩":"",p.cards_per_pack?"1팩 "+p.cards_per_pack+"장":""].filter(Boolean).join(" · ");
  const price=Number.isFinite(p.msrp?.amount)?"제조사 정가 "+(p.msrp.currency==="KRW"?p.msrp.amount.toLocaleString("ko-KR")+"원":"$"+p.msrp.amount.toFixed(2))+"/"+p.msrp.unit:"정가 미확인";
  return '<article class="boxkb-official-card"><b>'+esc(labels[p.product_type])+' · '+esc(p.name)+'</b><small> ['+esc(p.set_code)+'] · '+esc(p.country)+'</small><div>'+esc(date)+' · '+esc(specs||"구성 추가 검증 필요")+'</div><strong>'+esc(price)+'</strong><small>'+esc(p.notes||"")+'</small><a href="'+esc(p.source)+'" target="_blank" rel="noopener noreferrer">제조사 원문 ↗</a></article>';
 }).join("");
 box.innerHTML='<summary>🏭 제조사 공식 상품정보 '+chosen.length+'건 <small>출시일 · 팩 구성 · 정가 (거래시세 아님)</small></summary><div class="boxkb-official-body"><p>공식 상품 사양만 표시합니다. 미개봉 BOX·프리릴리즈 BOX·낱팩을 구분하며 중고 시세나 실거래로 집계하지 않습니다.</p>'+(cards||'<p>선택 조건에 맞는 제조사 검증 상품정보가 없습니다.</p>')+'</div>';
}
async function init(){
 try{const res=await fetch(URL_FILE+"?_="+Date.now(),{cache:"no-store"});if(res.ok){const x=await res.json();if(x?.schema_version===1&&Array.isArray(x.products))rows=x.products.slice(0,100).filter(trusted)}}catch(_){rows=[]}
 render();
 document.addEventListener("change",e=>{if(e.target?.id==="boxKbGame")render()});
 document.addEventListener("click",e=>{if(e.target?.closest?.(".box-kb-country"))setTimeout(render,0)});
 document.addEventListener("visibilitychange",()=>{if(!document.hidden)render()});
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",()=>setTimeout(init,950));else setTimeout(init,950);
})();
