"""Hourly bounded diagnostics from the existing Termux supervisor. Never read photos."""
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import time

from safe_runtime import atomic_write_json, safe_read_text, exclusive_file_lock
from execution.tablet_collection_report_v899 import ROUTES, read_snapshot, issue_hints, REASONS
from execution.tablet_autonomy_hold_readback_20261205 import read_log, RECOVERY_ACTIONS

NAME = 'TCG_TABLET_DIAGNOSTICS_V1.json'


AUTONOMY_FAILURES = frozenset({'PRECHECK_FAILED', 'SELFTEST_FAILED', 'FAILED', 'ERROR'})


def snapshot(directory, result, now):
    data = {'at': int(now), 'supervisor': 'HOLD', 'collection': 'UNAVAILABLE',
            'autonomy': 'UNKNOWN', 'learning_ok': None}
    if result.get('status') == 'SUPERVISING':
        data['supervisor'] = 'SUPERVISING'
        sha = result.get('running', {}).get('running_build_sha')
        if isinstance(sha, str) and re.fullmatch('[a-f0-9]{40}', sha):
            data['runtime'] = sha
        ok = result.get('learning', {}).get('ok')
        if type(ok) is bool:
            data['learning_ok'] = ok
    try:
        auto = read_snapshot(ROUTES['auto'])
        last = auto.get('last_result')
        if isinstance(last, dict):
            counts = {k:last[k] for k in ('scanned','saved','errors','skipped','metadata_enriched')
                      if type(last.get(k)) is int and 0 <= last[k] <= 10**7}
            issues = last.get('issues', [])
            summary = issue_hints(issues)
            hints = summary['hint_counts']
            data['detail_hints'] = summary['detail_hint_counts']
            # A report can repeat the same collection for several hours.
            try:
                dt = datetime.fromisoformat(last.get('run_at'))
                if dt.tzinfo and 0 < dt.timestamp() <= now:
                    data['collection_at'] = int(dt.timestamp())
            except (TypeError, ValueError, OverflowError, OSError):
                pass
            sources = last.get('per_source')
            if isinstance(sources, dict):
                from tablet_image_auto_v2 import SUPPORTED
                data['source_errors'] = {}
                for game, region in sorted(SUPPORTED):
                    key = game+'|'+region
                    entry = sources.get(key)
                    n = entry.get('errors') if isinstance(entry, dict) else None
                    if type(n) is int and 0 < n <= 10**7:
                        data['source_errors'][key] = n
            codes = sorted(set(hints) & REASONS)
            if any(isinstance(msg,str) and '보관함 목록 용량' in msg for msg in issues):
                codes.append('INDEX_FULL')
            data.update(collection='LAST_RESULT', counts=counts, codes=codes,
                        deferred=last.get('deferred') is True)
        if auto.get('auto_enabled') is False:
            data['collection'] = 'DISABLED'
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        pass
    state = directory.parent / 'scheduled-update'
    try:
        fields = dict(line.split('=', 1) for line in safe_read_text(
            state/'autonomy-status.env', max_bytes=8192).splitlines() if '=' in line)
        outcome = fields.get('AUTONOMY_RESULT')
        if outcome == 'OK':
            outcome = 'PASS'
        if outcome in ('PASS', 'HOLD') or outcome in AUTONOMY_FAILURES:
            data['autonomy'] = outcome
        path = Path(fields.get('AUTONOMY_LOG', ''))
        if (outcome == 'HOLD' and path.parent == state/'logs' and not state.is_symlink()
                and not path.parent.is_symlink() and re.fullmatch(r'autonomy-\d{8}-\d{6}\.log',path.name)):
            summary = read_log(path)
            selected = summary.get('selected_gate_action')
            data['recovery'] = {
                'candidates': sorted(RECOVERY_ACTIONS.intersection(summary.get('recovery_action_candidates', []))),
                'selected_recovery': selected in RECOVERY_ACTIONS if selected else None,
                'repeat_risk': summary.get('repeated_hold_risk') is True,
            }
            data['high_drift'] = 'HIGH_DRIFT_RECOVERY_ONLY' in summary['first_gate_reasons']
            data['source_health_largest'] = summary['largest_change_dimension'] == 'source_health'
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    return data


def delivery_enabled(repo):
    # Respect main cloud-off. A leftover rclone account alone grants no permission.
    expected = (f"0 8,20 * * * cd '{repo}' && bash '{repo}/TABLET_GDRIVE_SYNC.sh' >> "
                f"'{Path.home()}/.local/state/tcg-grader/gdrive-sync/cron.log' 2>&1")
    current = subprocess.check_output(['crontab','-l'], text=True, timeout=3,
                                      stderr=subprocess.DEVNULL)
    return expected in current.splitlines()


def record(repo, directory, result):
    with exclusive_file_lock(directory/'diagnostic', timeout_seconds=.1, stale_seconds=120):
        target = directory/NAME
        if target.is_symlink():
            return 'UNSAFE_PATH'
        now = time.time()
        if target.exists() and 0 <= now-target.stat().st_mtime < 3600:
            return 'RECENT'
        report = {'schema':1, 'snapshot':snapshot(directory, result, now)}
        # Count observations, not unique runs. A stalled job may appear repeatedly.
        history = directory/'diagnostic-hours.json'
        if history.is_symlink():
            return 'UNSAFE_PATH'
        prior = []
        if history.exists():
            try:
                prior = json.loads(safe_read_text(history,max_bytes=16384))
            except (OSError,ValueError,RecursionError):
                prior = []
        allowed = REASONS | {'AUTONOMY_'+key for key in AUTONOMY_FAILURES} | {'INDEX_FULL','HIGH_DRIFT','NO_SNAPSHOT','SUPERVISOR_HOLD'}
        samples = []
        for item in prior[-23:] if isinstance(prior,list) else []:
            if (isinstance(item,dict) and type(item.get('at')) is int and
                    0 < now-item['at'] < 86400 and isinstance(item.get('codes'),list)):
                samples.append({'at':item['at'], 'codes':[c for c in sorted(allowed) if c in item['codes']]})
        latest = report['snapshot']
        codes = set(latest.get('codes',[]))
        if latest.get('autonomy') in AUTONOMY_FAILURES:
            codes.add('AUTONOMY_'+latest['autonomy'])
        if latest.get('high_drift'): codes.add('HIGH_DRIFT')
        if latest['collection']=='UNAVAILABLE': codes.add('NO_SNAPSHOT')
        if latest['supervisor']=='HOLD': codes.add('SUPERVISOR_HOLD')
        samples.append({'at':int(now),'codes':sorted(codes)})
        atomic_write_json(history,samples)
        report['observations_24h'] = len(samples)
        report['issue_observations_24h'] = {c:sum(c in item['codes'] for item in samples)
                                            for c in sorted(allowed) if any(c in item['codes'] for item in samples)}
        atomic_write_json(target, report)
        # Serialize newly constructed fields only. No old file, path, URL, message or token.
        try:
            if not delivery_enabled(repo):
                return 'LOCAL_ONLY'
            payload = json.dumps(report, allow_nan=False, separators=(',',':')).encode()
            if len(payload) > 2048:
                # Preserve the original bounded report when new optional detail grows.
                for key in ('source_errors','detail_hints','recovery'):
                    latest.pop(key, None)
                payload = json.dumps(report, allow_nan=False, separators=(',',':')).encode()
                if len(payload) > 2048:
                    return 'LOCAL_ONLY'
            subprocess.run(['rclone','rcat','gdrive:TCG_Grader_Sync/receipts/'+NAME,
                            '--retries','1','--low-level-retries','1','--timeout','8s'],
                           input=payload, capture_output=True, check=True, timeout=15)
            return 'SENT'
        except FileNotFoundError:
            return 'LOCAL_ONLY'
        except (OSError, subprocess.SubprocessError):
            return 'DELIVERY_PENDING'
