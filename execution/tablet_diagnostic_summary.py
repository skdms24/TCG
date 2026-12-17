"""Hourly bounded diagnostics from the existing Termux supervisor. Never read photos."""
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import time

from safe_runtime import atomic_write_json, safe_read_text, exclusive_file_lock
from execution.tablet_collection_report_v899 import ROUTES, read_snapshot, issue_hints, REASONS, SnapshotError
from execution.tablet_autonomy_hold_readback_20261205 import read_log, RECOVERY_ACTIONS

NAME = 'TCG_TABLET_DIAGNOSTICS_V1.json'


AUTONOMY_FAILURES = frozenset({'PRECHECK_FAILED', 'SELFTEST_FAILED', 'FAILED', 'ERROR'})


def _run_time(value, now):
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo and 1 <= dt.timestamp() <= now:
            return int(dt.timestamp())
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return None


def _sample(at, codes, data, now):
    sample = {'at':at, 'codes':sorted(codes)}
    for key in ('collection_at','autonomy_at'):
        stamp = data.get(key)
        if type(stamp) is int and 0 < stamp <= at and now - stamp < 86400:
            sample[key] = stamp
    if 'collection_at' in sample and data.get('zero_save_error') is True:
        sample['zero_save_error'] = True
    return sample


def _image_progress(data, result):
    # Query/job success does not describe the separate image learning adapter.
    learning = result.get('learning')
    image = learning.get('image_learning') if isinstance(learning, dict) else None
    if not isinstance(image, dict):
        return
    status = image.get('status')
    if status not in ('WAITING_FOR_REVIEWED_RAW_PHOTOS', 'WAITING_FOR_FIRST_SIX_HOUR_CYCLE',
                      'HOLD', 'DEFERRED_RESOURCE_BUDGET', 'CHECKED', 'LAST_OBSERVED'):
        return
    data['image_learning'] = status
    if result.get('learning_status_cached') is True:
        data['image_learning_cached'] = True
        return
    if result.get('learning_status_cached') is not False or status != 'CHECKED':
        return
    cycle = image.get('last_cycle')
    models = cycle.get('models') if isinstance(cycle, dict) else None
    if isinstance(models, list) and models and all(
            isinstance(m, dict) and type(m.get('training_attempted')) is bool for m in models):
        data['image_training_attempted'] = any(m['training_attempted'] for m in models)


def snapshot(directory, result, now):
    data = {'at': int(now), 'supervisor': 'HOLD', 'collection': 'UNAVAILABLE',
            'autonomy': 'UNKNOWN', 'learning_ok': None}
    if result.get('status') == 'SUPERVISING':
        data['supervisor'] = 'SUPERVISING'
        sha = result.get('running', {}).get('running_build_sha')
        if isinstance(sha, str) and re.fullmatch('[a-f0-9]{40}', sha):
            data['runtime'] = sha
        _image_progress(data, result)
        learning = result.get('learning')
        ok = learning.get('ok') if isinstance(learning, dict) else None
        if type(ok) is bool:
            data['learning_ok'] = ok
    try:
        auto = read_snapshot(ROUTES['auto'])
        last = auto.get('last_result')
        if isinstance(last, dict):
            counts = {k:last[k] for k in ('scanned','saved','errors','skipped','metadata_enriched')
                      if type(last.get(k)) is int and 0 <= last[k] <= 10**7}
            issues = last.get('issues', [])
            try:
                summary = issue_hints(issues)
            except SnapshotError:
                # Counters, timestamps and per-source totals are independent
                # of the malformed issue list. Do not scan it for hints.
                issues = []
                hints = {'SCHEMA': 1}
            else:
                hints = summary['hint_counts']
                data['detail_hints'] = summary['detail_hint_counts']
                issues = [msg for msg in issues if isinstance(msg, str) and len(msg) <= 4000]
            # A report can repeat the same collection for several hours.
            stamp = _run_time(last.get('run_at'), now)
            if stamp is not None:
                data['collection_at'] = stamp
                interval = result.get('collection_interval_seconds')
                job = auto.get('job')
                if (data['supervisor'] == 'SUPERVISING' and auto.get('auto_enabled') is True
                        and isinstance(job, dict) and job.get('running') is False
                        and type(interval) is int and interval > 0 and now-stamp >= 2*interval):
                    data['collection_late'] = True
            sources = last.get('per_source')
            if isinstance(sources, dict):
                from tablet_image_auto_v2 import SUPPORTED
                data['source_errors'] = {}
                waits = []
                for game, region in sorted(SUPPORTED):
                    key = game+'|'+region
                    entry = sources.get(key)
                    # Only the exact region-qualified policy message identifies a wait.
                    if isinstance(entry, dict) and key + ': 출처 요청 예산 도달' in issues:
                        waits.append(key)
                    n = entry.get('errors') if isinstance(entry, dict) else None
                    if type(n) is int and 0 < n <= 10**7:
                        data['source_errors'][key] = n
                if waits:
                    data['budget_wait_sources'] = waits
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
    data.update(_update_receipt(state, data.get("runtime"), now))
    try:
        fields = dict(line.split('=', 1) for line in safe_read_text(
            state/'autonomy-status.env', max_bytes=8192).splitlines() if '=' in line)
        outcome = fields.get('AUTONOMY_RESULT')
        if outcome == 'OK':
            outcome = 'PASS'
        if outcome in ('PASS', 'HOLD') or outcome in AUTONOMY_FAILURES:
            data['autonomy'] = outcome
            stamp = _run_time(fields.get('AUTONOMY_LAST_RUN'), now)
            if stamp is not None:
                data['autonomy_at'] = stamp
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
                samples.append(_sample(item['at'], [c for c in allowed if c in item['codes']], item, now))
        latest = report['snapshot']
        codes = set(latest.get('codes',[]))
        if latest.get('autonomy') in AUTONOMY_FAILURES:
            codes.add('AUTONOMY_'+latest['autonomy'])
        if latest.get('high_drift'): codes.add('HIGH_DRIFT')
        if latest['collection']=='UNAVAILABLE': codes.add('NO_SNAPSHOT')
        if latest['supervisor']=='HOLD': codes.add('SUPERVISOR_HOLD')
        counts = latest.get('counts', {})
        failed = counts.get('saved') == 0 and counts.get('errors', 0) > 0
        samples.append(_sample(int(now), codes, dict(latest, zero_save_error=failed), now))
        # Count only distinct execution times seen by this supervisor.
        report['observed_runs_24h'] = {
            'collection':len({s['collection_at'] for s in samples if 'collection_at' in s}),
            'zero_save_errors':len({s['collection_at'] for s in samples if s.get('zero_save_error')}),
            'high_drift':len({s['autonomy_at'] for s in samples
                              if 'autonomy_at' in s and 'HIGH_DRIFT' in s['codes']}),
        }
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
            # Shed optional fields one at a time, retaining actual error counts last.
            for key in ('budget_wait_sources','detail_hints','recovery','image_training_attempted','image_learning_cached','image_learning','source_errors'):
                if len(payload) <= 2048:
                    break
                latest.pop(key, None)
                payload = json.dumps(report, allow_nan=False, separators=(',',':')).encode()
            if len(payload) > 2048:
                return 'LOCAL_ONLY'
            # Retry the same bounded snapshot once. Never reload a local file
            # for delivery or count a transport failure as a new observation.
            command = ['rclone','rcat','gdrive:TCG_Grader_Sync/receipts/'+NAME,
                       '--retries','1','--low-level-retries','1','--timeout','8s']
            for attempt in range(2):
                try:
                    subprocess.run(command, input=payload, capture_output=True,
                                   check=True, timeout=15)
                    return 'SENT'
                except subprocess.TimeoutExpired:
                    if attempt:
                        return 'DELIVERY_PENDING'
                    time.sleep(2)
                    if not delivery_enabled(repo):
                        return 'LOCAL_ONLY'
        except FileNotFoundError:
            return 'LOCAL_ONLY'
        except (OSError, subprocess.SubprocessError):
            return 'DELIVERY_PENDING'


def _update_receipt(state, runtime, now):
    """Observe the updater's last check without exporting its message or SHAs."""
    path = state / 'status.env'
    invalid = {'update_result':'INVALID'}
    try:
        if state.is_symlink() or path.is_symlink():
            return invalid
        lines = safe_read_text(path, max_bytes=8192).splitlines()
    except FileNotFoundError:
        return {'update_result':'MISSING'}
    except (ValueError, OSError):
        return invalid
    if len(lines) != 5:
        return invalid
    fields = {}
    for line in lines:
        key, sep, value = line.partition('=')
        if not sep or key in fields:
            return invalid
        fields[key] = value
    if fields.keys() != {'LAST_CHECK','RESULT','LOCAL_SHA','REMOTE_SHA','MESSAGE'}:
        return invalid
    stamp = _run_time(fields['LAST_CHECK'], now)
    result = fields['RESULT']
    if stamp is None or result not in ('UPDATED','UP_TO_DATE','LOCAL_CHANGES_HOLD',
                                        'POSTCHECK_MISMATCH','FETCH_FAILED','UPDATE_FAILED'):
        return invalid
    if now - stamp >= 86400:
        return {'update_result':'STALE','update_at':stamp}
    report = {'update_result':result, 'update_at':stamp}
    if result in ('UPDATED','UP_TO_DATE'):
        local = fields['LOCAL_SHA']
        if (not re.fullmatch('[a-f0-9]{40}', local) or local == '0'*40
                or local != fields['REMOTE_SHA']):
            return invalid
        if runtime is not None:
            report['update_runtime_match'] = (runtime == local)
    return report
