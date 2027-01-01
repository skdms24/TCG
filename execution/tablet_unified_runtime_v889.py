"""Explicit local startup adapter: one existing scheduler, real repair, unified UI.

Run with python -m execution.tablet_unified_runtime_v889 after reviewed delivery.
No source rewriting, second scheduler, automatic installation or model training.
"""
from pathlib import Path
import time
import threading
import hashlib
import ipaddress
import os
import stat
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qs

import safe_runtime  # noqa: F401  # Block Pillow ImageMath on standalone imports.

import tablet_image_auto_v2 as auto
import tablet_image_library_v1 as library
from execution.tablet_image_unified_v888 import repair_existing, export_html
from execution.tablet_image_recheck_review_v887 import read_live
from execution.tablet_entity_store_v892 import reconcile
from execution.tablet_feature_inventory_v894 import annotate, render_directory
from execution.tablet_target_image_v895 import collect as collect_target_images
from execution.tablet_collection_receipt_v901 import startup_revision, stamp

_ORIGINAL_COLLECT = auto.collect_once
_INSTALLED = False
_COLLECTOR_REVISION = None
_WORKSPACE = None


def collect_once(repo, stop=None, sleeper=time.sleep):
    """Shared persisted quota/time window for metadata repair AND photo collection."""
    if getattr(auto._BUDGET_CONTEXT, 'current', None) is not None:
        raise ValueError('중첩 수집 실행 차단')
    cycle_started = datetime.now(timezone.utc).isoformat()
    stop = stop or threading.Event()
    root = library.storage_root()
    with auto._LOCK:
        state = auto._state(root)
    def save_budget():
        with auto._LOCK:
            state['enabled'] = auto._state(root)['enabled']
            auto._save(root, state)
    budget = auto.policy.Budget(state, save_budget)
    auto._BUDGET_CONTEXT.current = budget
    try:
        with library.LOCK:
            records = library._load(root)['items']
        repaired = repair_existing(auto, root, state, records, budget, stop)
        from execution.tablet_card_facts_v904 import collect as collect_card_facts
        try:
            card_facts = collect_card_facts(auto, root, records, budget, stop)
        except (OSError, ValueError, TypeError):
            card_facts = {'attempted':0,'saved':0,'pending':None,'deferred':False,'issues':['카드 상세·시세 보완 보류 · 이전 자료 보존']}
        try:
            targeted = collect_target_images(auto, library, repo, root, state, budget, stop)
        except (OSError, ValueError, TypeError):
            targeted = {'attempted':0,'saved':0,'stored_bytes':0,'compression_bytes_saved':0,'issues':['정확 이미지 보완 대기'],'deferred':False}
        result = auto._collect_once(repo, stop=stop, sleeper=sleeper)
        result['target_image_repair'] = targeted
        result['card_facts_repair'] = card_facts
        result['issues'].extend(card_facts['issues'])
        result['errors'] += len(card_facts['issues'])
        result['deferred'] = result['deferred'] or card_facts['deferred']
        for key in ('saved','stored_bytes','compression_bytes_saved'):
            result[key] = result.get(key,0) + targeted[key]
        result['scanned'] = result.get('scanned',0) + targeted['attempted']
        result['issues'].extend(targeted['issues'])
        result['errors'] += len(targeted['issues'])
        result['deferred'] = result['deferred'] or targeted['deferred']
        result['metadata_enriched'] += repaired['enriched']
        result['metadata_repair_attempted'] += repaired['attempted']
        result['issues'].extend(repaired['issues'])
        result['errors'] += len(repaired['issues'])
        result['deferred'] = result['deferred'] or repaired['deferred']
        result['unified_metadata_repair'] = repaired
        try:
            live = read_live(Path(repo))
            if live.get('ok') is not True or not isinstance(live.get('unified_catalog'), list):
                raise ValueError('incomplete unified feed')
            result['canonical_store'] = reconcile(live['unified_catalog'], root)
        except (OSError, ValueError, TypeError):
            result['canonical_store'] = {'ok':False, 'status':'HOLD_PREVIOUS_ENTITY_STORE'}
            result['errors'] += 1
            result['issues'].append('통합 기록 확인 필요 · 이전 기록 보존')
        result = stamp(result, _COLLECTOR_REVISION, cycle_started,
                       datetime.now(timezone.utc).isoformat(),
                       getattr(getattr(auto, 'fetch_json', None), '_tcg_raw_json_v900', False) is True)
        with auto._LOCK:
            state['last_result'] = result
            save_budget()
        return result
    finally:
        del auto._BUDGET_CONTEXT.current


def feature_navigation(repo):
    """Derive links from existing feature shortcuts so new UI cannot drop a menu."""
    import html
    from html.parser import HTMLParser
    from urllib.parse import quote
    class Features(HTMLParser):
        def __init__(self):
            super().__init__(); self.rows = []; self.current = None; self.small = 0
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'a' and 'feature-shortcut' in attrs.get('class', '').split():
                key = attrs.get('data-feature-key', '')
                if key and attrs.get('href', '').startswith('#'):
                    self.current = [key, []]
            if tag == 'small': self.small += 1
        def handle_data(self, data):
            if self.current is not None and not self.small: self.current[1].append(data)
        def handle_endtag(self, tag):
            if tag == 'small': self.small = max(0, self.small - 1)
            if tag == 'a' and self.current is not None:
                self.rows.append((self.current[0], ''.join(self.current[1]).strip()))
                self.current = None
    from execution.tablet_feature_inventory_v894 import read_source
    parser = Features(); parser.feed(read_source(repo))
    links = ''.join('<a style="padding:10px;display:inline-block" href="/index.html?feature=' + quote(key, safe='') + '">' + html.escape(label) + '</a>' for key, label in parser.rows)
    return '<a href="/tablet-features" style="display:block;padding:12px">전체 기능·고급 도구 목록 →</a><details><summary>기존 전체 기능 · 시세·행사·구매처·촬영·학습·관리</summary><nav aria-label="기존 전체 기능">' + links + '</nav></details>'


FEATURE_BOOT = """<script>window.addEventListener('load',()=>{const params=new URLSearchParams(location.search),key=params.get('feature');if(key){const link=Array.from(document.querySelectorAll('.feature-shortcut[data-feature-key]')).find(x=>x.dataset.featureKey===key);if(link)link.click();return;}const id=params.get('target');if(!id)return;const target=Array.from(document.querySelectorAll('[data-tcg-migration-target]')).find(x=>x.id===id);if(!target)return;let panel=target;while(panel){if(window.TCGFeatureCategoryNav?.openTarget?.(panel.id))break;panel=panel.parentElement?.closest('section[id]');}if(target.tagName==='DETAILS')target.open=true;target.scrollIntoView({block:'start'});});</script>"""


def send_html(handler, page):
    content=page.encode('utf-8')
    handler.send_response(200)
    handler.send_header('Content-Type','text/html; charset=utf-8')
    handler.send_header('Content-Length',str(len(content)))
    handler.send_header('Cache-Control','private, no-store')
    handler.send_header('X-Content-Type-Options','nosniff')
    handler.end_headers();handler.wfile.write(content)


_REMOTE_READ_PATHS = frozenset((
    '/', '/index.html', '/tablet-unified', '/tablet_market_hub_v881.html',
    '/tablet-features', '/tablet-events-all', '/api/local-card-images/catalog-links',
))
_REMOTE_DISPLAY_PREFIX = '/api/local-card-images/display/'


def _approved_tailscale_read(handler):
    """Opt-in exact peer addresses; do not extend the private library write guard."""
    try:
        if handler.command != 'GET':
            return False
        if not handler.path.startswith('/') or handler.path.startswith('//'):
            return False
        path = urlsplit(handler.path).path
        if path not in _REMOTE_READ_PATHS and not path.startswith(_REMOTE_DISPLAY_PREFIX):
            return False
        peer = ipaddress.ip_address(handler.client_address[0])
        network = ipaddress.ip_network('100.64.0.0/10')
        if peer not in network:
            return False
        config = Path.home() / '.config' / 'tcg-grader' / 'tailscale-read-peers.txt'
        fd = os.open(config, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_size > 4096):
                return False
            raw = source.read(4097)
        if len(raw) > 4096:
            return False
        allowed = set()
        for line in raw.decode('ascii').splitlines():
            if line.strip():
                address = ipaddress.ip_address(line.strip())
                if address not in network:
                    return False
                allowed.add(address)
        return peer in allowed
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def make_handler(base):
    class UnifiedHandler(base):
        def json(self, data, status=200):
            if urlsplit(self.path).path in ('/api/health', '/api/v135-health') and isinstance(data, dict):
                data = dict(data, unified_runtime={
                    'schema_version': 902, 'adapter_active': True,
                    'collector_hook_active': auto.collect_once is collect_once,
                    'provider_json_hook_active': getattr(getattr(auto, 'fetch_json', None), '_tcg_raw_json_v900', False) is True,
                    'card_facts_hook_active': getattr(getattr(auto, 'fetch_json', None), '_tcg_card_facts_v904', False) is True,
                    'startup_revision': _COLLECTOR_REVISION}, workspace_ui=_WORKSPACE)
            return super().json(data, status)

        def do_GET(self):
            if not self._require_request_host():
                return
            path = urlsplit(self.path).path
            display_prefix = '/api/local-card-images/display/'
            is_display = path.startswith(display_prefix)
            if path not in ('/tablet-unified', '/api/local-card-images/catalog-links', '/', '/index.html', '/tablet_market_hub_v881.html', '/tablet-features', '/tablet-events-all') and not is_display:
                return super().do_GET()
            if not (library._local_request(self) or _approved_tailscale_read(self)):
                return self.json({'ok': False, 'error': '기기 내부 접속 전용'}, 403)
            try:
                if is_display:
                    image_id = path[len(display_prefix):]
                    if not library.ID_PATTERN.fullmatch(image_id):
                        return self.json({'ok': False, 'error': '사진 식별정보 오류'}, 400)
                    from execution.tablet_display_fast_v901 import read_display
                    from PIL import Image
                    import io
                    content, _ = read_display(image_id)
                    with Image.open(io.BytesIO(content)) as checked:
                        mime = Image.MIME[checked.format]
                    self.send_response(200)
                    self.send_header('Content-Type', mime)
                    self.send_header('Content-Length', str(len(content)))
                    self.send_header('Cache-Control', 'private, no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.end_headers(); self.wfile.write(content)
                    return
                if path == '/api/local-card-images/catalog-links':
                    return self.json(read_live(Path(self.directory)))
                from execution.tablet_menu_shell_v903 import compose
                options = parse_qs(urlsplit(self.path).query)
                initial = 'events' if path == '/tablet-events-all' else 'features' if path == '/tablet-features' else 'home'
                if path == '/tablet_market_hub_v881.html':
                    import tcg_updater as core
                    target = Path(self.directory) / 'execution/tablet_market_hub_v881.html'
                    with core.open_safe_binary(target, max_bytes=core.MAX_SAFE_FILE_BYTES) as source:
                        document = source.read().decode('utf-8')
                    page = compose(self.directory, options=options, document=document, compatibility=True)
                else:
                    page = compose(self.directory, options=options, initial=initial)
                return send_html(self, page)
            except (OSError, ValueError, TypeError, UnicodeError):
                return self.json({'ok': False, 'error': '통합 자료 확인 보류 · 원본 보존'}, 503)
    return UnifiedHandler


def install(runtime):
    """Install before main starts its existing scheduler; fail on active workers."""
    global _INSTALLED, _WORKSPACE
    with auto._LOCK:
        if _INSTALLED:
            return
        if auto._THREAD is not None or auto._SCHEDULER is not None or auto.collect_once is not _ORIGINAL_COLLECT:
            raise RuntimeError('기존 서버/수집기 종료 후 시작해야 합니다')
        from execution.tablet_provider_json_v900 import install as install_provider_json
        install_provider_json(auto)
        from execution.tablet_backlog_priority_v893 import install as install_backlog_priority
        from execution.tablet_card_facts_v904 import install as install_card_facts
        install_card_facts(auto)
        install_backlog_priority(auto, lambda: library.storage_root())
        root = Path(__file__).resolve().parent
        _WORKSPACE = {
            'schema': 'tcg-card-box-library/v1017',
            'shell_sha256': hashlib.sha256((root / 'tablet_menu_shell_v903.py').read_bytes()).hexdigest(),
            'script_sha256': hashlib.sha256((root / 'tablet_menu_shell_v903.js').read_bytes()).hexdigest(),
        }
        runtime.Handler = make_handler(runtime.Handler)
        auto.collect_once = collect_once
        _INSTALLED = True


def main():
    global _COLLECTOR_REVISION
    _COLLECTOR_REVISION = startup_revision(Path(__file__).resolve().parents[1])
    import tcg_updater_v135 as runtime
    import event_priority_watch
    from execution.tablet_event_freshness_v891 import install as install_event_freshness
    install_event_freshness(event_priority_watch)
    import multi_route_event_discovery
    from execution.tablet_event_coverage_v896 import install as install_event_coverage, install_update
    install_event_coverage(multi_route_event_discovery, Path(__file__).resolve().parents[1])
    install_update(runtime.core, Path(__file__).resolve().parents[1])
    install(runtime)
    print('[TCG_UNIFIED_V902] 화면·수집·JSON 통합 어댑터 설치 완료', flush=True)
    return runtime.main()


if __name__ == '__main__':
    raise SystemExit(main())
