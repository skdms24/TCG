#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${HOME}/.local/state/tcg-grader/scheduled-update"
LOG_DIR="${STATE_DIR}/logs"
STATUS_FILE="${STATE_DIR}/status.env"
AUTONOMY_STATUS_FILE="${STATE_DIR}/autonomy-status.env"
LEARNING_STATUS_FILE="${STATE_DIR}/learning-status.env"
BOOT_HEARTBEAT_FILE="${STATE_DIR}/boot-heartbeat.env"
BOOT_LOOP_PID_FILE="${STATE_DIR}/boot-loop.pid"
LOCK_DIR="${STATE_DIR}/lock"
LOCK_PID="${LOCK_DIR}/pid"
BOOT_DIR="${HOME}/.termux/boot"
BOOT_FILE="${BOOT_DIR}/tcg-grader-scheduled-update.sh"
SCHEDULE_HOUR="23"
SCHEDULE_MINUTE="00"
SCHEDULER_VERSION="daily-2300-kst-v3"
HEARTBEAT_STALE_GRACE_SECONDS="3600"
OFFICIAL_HTTPS="https://github.com/skdms24/TCG.git"

is_official_origin() {
  case "${1:-}" in
    https://github.com/skdms24/TCG|https://github.com/skdms24/TCG.git|https://github.com/skdms24/TCG/|https://github.com/skdms24/TCG.git/|git@github.com:skdms24/TCG|git@github.com:skdms24/TCG.git|ssh://git@github.com/skdms24/TCG|ssh://git@github.com/skdms24/TCG.git)
      return 0 ;;
    *) return 1 ;;
  esac
}

canonical_origin_config() {
  # Require exactly one literal origin, and reject Git URL rewriting before a
  # canonical fetch can write refs/remotes/origin/main.
  local raw resolved literal
  # Sentinel preserves trailing blank rows that shell substitution would strip.
  raw="$(git config --get-all remote.origin.url 2>/dev/null && printf .)" || return 1
  resolved="$(git remote get-url --all origin 2>/dev/null && printf .)" || return 1
  literal="$(git ls-remote --get-url "$OFFICIAL_HTTPS" 2>/dev/null && printf .)" || return 1
  raw="${raw%$'\n.'}"
  resolved="${resolved%$'\n.'}"
  literal="${literal%$'\n.'}"
  is_official_origin "$raw" && [ "$raw" = "$resolved" ] && [ "$literal" = "$OFFICIAL_HTTPS" ]
}

mkdir -p "$LOG_DIR"

now() { date '+%Y-%m-%dT%H:%M:%S%z'; }
sha() { git -C "$ROOT" rev-parse "$1" 2>/dev/null || printf 'unknown'; }

pid_cmdline() {
  local pid="$1"
  case "$pid" in ''|*[!0-9]*) return 1 ;; esac
  [ -r "/proc/$pid/cmdline" ] || return 1
  tr '\000' ' ' 2>/dev/null <"/proc/$pid/cmdline"
}

pid_matches_mode() {
  local pid="$1" mode="$2" cmdline=""
  case "$pid" in ''|*[!0-9]*) return 1 ;; esac
  kill -0 "$pid" 2>/dev/null || return 1
  cmdline="$(pid_cmdline "$pid")" || return 1
  [[ "$cmdline" == *"TABLET_SCHEDULED_UPDATE.sh"* ]] || return 1
  [[ " $cmdline " == *" $mode "* ]]
}

pid_matches_update() {
  pid_matches_mode "$1" "run" || pid_matches_mode "$1" "now"
}

read_boot_loop_pid() {
  local first=""
  [ -r "$BOOT_LOOP_PID_FILE" ] || return 0
  first="$(sed -n '1p' "$BOOT_LOOP_PID_FILE" 2>/dev/null || true)"
  case "$first" in
    PID=*) printf '%s' "${first#PID=}" ;;
    *) printf '%s' "$first" ;;
  esac
}

read_boot_loop_version() {
  local version=""
  [ -r "$BOOT_LOOP_PID_FILE" ] || { printf 'none'; return 0; }
  version="$(sed -n 's/^VERSION=//p' "$BOOT_LOOP_PID_FILE" 2>/dev/null | head -n1)"
  if [ -n "$version" ]; then printf '%s' "$version"; else printf 'legacy'; fi
}

read_heartbeat_next_run() {
  local next=""
  [ -r "$BOOT_HEARTBEAT_FILE" ] || return 0
  next="$(sed -n 's/^HEARTBEAT_NEXT_RUN_KST=//p' "$BOOT_HEARTBEAT_FILE" 2>/dev/null | head -n1)"
  printf '%s' "$next"
}

heartbeat_is_stale() {
  local next=""
  next="$(read_heartbeat_next_run)"
  [ -n "$next" ] || return 0
  python - "$next" "$HEARTBEAT_STALE_GRACE_SECONDS" <<'PY'
from datetime import datetime
import sys

try:
    target = datetime.strptime(sys.argv[1], "%Y-%m-%dT%H:%M:%S%z")
    grace = max(0, int(sys.argv[2]))
except (TypeError, ValueError):
    raise SystemExit(0)

now = datetime.now(target.tzinfo)
raise SystemExit(0 if now.timestamp() > target.timestamp() + grace else 1)
PY
}

write_boot_loop_identity() {
  local pid="$1" tmp="${BOOT_LOOP_PID_FILE}.tmp.$$"
  cat >"$tmp" <<EOF_PID
PID=$pid
VERSION=$SCHEDULER_VERSION
EOF_PID
  mv "$tmp" "$BOOT_LOOP_PID_FILE"
}

next_run_kst() {
  python - "$SCHEDULE_HOUR" "$SCHEDULE_MINUTE" <<'PY'
from datetime import datetime, timedelta, timezone
import sys
h = int(sys.argv[1]); m = int(sys.argv[2])
tz = timezone(timedelta(hours=9))
now = datetime.now(tz)
target = now.replace(hour=h, minute=m, second=0, microsecond=0)
if target <= now:
    target += timedelta(days=1)
print(target.strftime('%Y-%m-%dT%H:%M:%S%z'))
PY
}

seconds_until_next_run() {
  python - "$SCHEDULE_HOUR" "$SCHEDULE_MINUTE" <<'PY'
from datetime import datetime, timedelta, timezone
import sys
h = int(sys.argv[1]); m = int(sys.argv[2])
tz = timezone(timedelta(hours=9))
now = datetime.now(tz)
target = now.replace(hour=h, minute=m, second=0, microsecond=0)
if target <= now:
    target += timedelta(days=1)
print(max(1, int((target - now).total_seconds())))
PY
}

termux_boot_state() {
  if command -v cmd >/dev/null 2>&1; then
    if cmd package path com.termux.boot 2>/dev/null | grep -q '^package:'; then
      printf 'detected'
    else
      printf 'not-detected'
    fi
    return 0
  fi
  if command -v pm >/dev/null 2>&1; then
    if pm path com.termux.boot 2>/dev/null | grep -q '^package:'; then
      printf 'detected'
    else
      printf 'not-detected'
    fi
    return 0
  fi
  printf 'unknown'
}

write_status() {
  local result="$1" message="$2" local_sha="$3" remote_sha="$4" tmp
  tmp="${STATUS_FILE}.tmp.$$"
  cat >"$tmp" <<EOF_STATUS
LAST_CHECK=$(now)
RESULT=$result
LOCAL_SHA=$local_sha
REMOTE_SHA=$remote_sha
SOURCE_REPOSITORY=skdms24/TCG
SOURCE_REMOTE=$OFFICIAL_HTTPS
MESSAGE=$message
EOF_STATUS
  mv "$tmp" "$STATUS_FILE"
}

write_autonomy_status() {
  local result="$1" message="$2" log_path="${3:-}" tmp
  tmp="${AUTONOMY_STATUS_FILE}.tmp.$$"
  cat >"$tmp" <<EOF_AUTONOMY
AUTONOMY_LAST_RUN=$(now)
AUTONOMY_RESULT=$result
AUTONOMY_MESSAGE=$message
AUTONOMY_LOG=$log_path
EOF_AUTONOMY
  mv "$tmp" "$AUTONOMY_STATUS_FILE"
}

run_autonomy_cycle() {
  local log rc
  log="${LOG_DIR}/autonomy-$(date '+%Y%m%d-%H%M%S').log"
  echo "[$(now)] 태블릿 자율진화 검증 시작" | tee -a "$log"

  if ! python "$ROOT/tablet_runtime_manifest.py" --check --compile >>"$log" 2>&1; then
    write_autonomy_status "PRECHECK_FAILED" "활성 런타임 묶음 검증 실패; 자율진화 미실행" "$log"
    echo "[경고] 자율진화 사전검증 실패. 기존 정책/모델을 유지합니다. 로그: $log" >&2
    return 11
  fi
  if ! python "$ROOT/tablet_autonomous_evolution_v400.py" --self-test >>"$log" 2>&1; then
    write_autonomy_status "SELFTEST_FAILED" "V400/V401 자율진화 자체검사 실패; 자율진화 미실행" "$log"
    echo "[경고] 자율진화 자체검사 실패. 기존 정책/모델을 유지합니다. 로그: $log" >&2
    return 12
  fi

  set +e
  (
    cd "$ROOT" || exit 1
    python tablet_autonomous_evolution_v400.py --domain tablet_gpt --execute-safe-learning --apply-capabilities --train-meta --apply-skills
  ) >>"$log" 2>&1
  rc=$?
  set -e

  if [ "$rc" -eq 0 ]; then
    write_autonomy_status "OK" "검증된 자료 기반 자율학습/판단/화면 정책 갱신 완료" "$log"
    echo "[OK] 태블릿 자율진화 사이클 완료"
    return 0
  fi

  # Exit 2 alone also covers argparse/errors. Require the final root result.
  if [ "$rc" -eq 2 ] && python "$ROOT/execution/tablet_autonomy_result.py" --log "$log" --exit-code "$rc"; then
    write_autonomy_status "HOLD" "검증/정책 조건에 따라 실행 보류; 상세 원인은 최종 실행 로그 확인" "$log"
    echo "[보류] 태블릿 자율진화 실행 보류. 로그: $log"
    return "$rc"
  fi

  write_autonomy_status "FAILED" "자율진화 사이클 실패; fail-closed로 기존 정책/모델 유지" "$log"
  echo "[경고] 자율진화 사이클 실패. 기존 정책/모델을 유지합니다. 로그: $log" >&2
  return "$rc"
}


capture_learning_status() {
  # Read the independent query/job label stores, never train or unlock V387.
  local report result tmp
  report="${LOG_DIR}/learning-$(date '+%Y%m%d-%H%M%S')-$$.json"
  result="UNAVAILABLE"
  if command -v timeout >/dev/null 2>&1; then
    if timeout 10s bash "$ROOT/main" learn-status >"${report}.tmp" 2>"${report}.err"; then
      if mv "${report}.tmp" "$report"; then result="RECORDED"; fi
    fi
  fi
  if [ "$result" != "RECORDED" ]; then
    rm -f -- "${report}.tmp"
  fi
  tmp="${LEARNING_STATUS_FILE}.tmp.$$"
  if ! {
    printf 'LEARNING_LAST_CHECK=%s\n' "$(now)"
    printf 'LEARNING_STATUS=%s\n' "$result"
    printf 'LEARNING_SOURCE_SHA=%s\n' "$(sha HEAD)"
    if [ "$result" = "RECORDED" ]; then
      printf 'LEARNING_STATUS_LOG=%s\n' "$report"
    else
      printf 'LEARNING_STATUS_LOG=unavailable\n'
    fi
  } >"$tmp"; then
    return 1
  fi
  mv "$tmp" "$LEARNING_STATUS_FILE"
}

write_boot_heartbeat() {
  local started_at="${1:-unknown}" tmp
  tmp="${BOOT_HEARTBEAT_FILE}.tmp.$$"
  cat >"$tmp" <<EOF_HEARTBEAT
BOOT_LOOP_STARTED_AT=$started_at
BOOT_LOOP_HEARTBEAT_AT=$(now)
BOOT_LOOP_PID=$$
BOOT_LOOP_VERSION=$SCHEDULER_VERSION
ROOT=$ROOT
UPDATE_SCHEDULE=DAILY_${SCHEDULE_HOUR}:${SCHEDULE_MINUTE}_KST
HEARTBEAT_NEXT_RUN_KST=$(next_run_kst)
EOF_HEARTBEAT
  mv "$tmp" "$BOOT_HEARTBEAT_FILE"
}

cleanup_lock() {
  rm -f "$LOCK_PID" 2>/dev/null || true
  rmdir "$LOCK_DIR" 2>/dev/null || true
}

cleanup_boot_loop_pid() {
  local recorded=""
  recorded="$(read_boot_loop_pid)"
  if [ "$recorded" = "$$" ]; then
    rm -f "$BOOT_LOOP_PID_FILE" 2>/dev/null || true
  fi
}

acquire_lock() {
  local owner=""
  if mkdir "$LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "$$" >"$LOCK_PID"
    trap cleanup_lock EXIT INT TERM HUP
    return 0
  fi
  if [ -r "$LOCK_PID" ]; then
    owner="$(cat "$LOCK_PID" 2>/dev/null || true)"
  fi
  case "$owner" in
    ''|*[!0-9]*) owner="" ;;
  esac
  if [ -n "$owner" ] && pid_matches_update "$owner"; then
    echo "[안내] 예약 업데이트가 이미 실행 중입니다(PID $owner)."
    exit 0
  fi
  rm -f "$LOCK_PID" 2>/dev/null || true
  if ! rmdir "$LOCK_DIR" 2>/dev/null; then
    echo "[오류] 오래된 예약 업데이트 잠금을 안전하게 복구하지 못했습니다." >&2
    exit 3
  fi
  if ! mkdir "$LOCK_DIR" 2>/dev/null; then
    echo "[오류] 예약 업데이트 잠금을 만들 수 없습니다." >&2
    exit 3
  fi
  printf '%s\n' "$$" >"$LOCK_PID"
  trap cleanup_lock EXIT INT TERM HUP
}

run_update() {
  acquire_lock
  cd "$ROOT"
  local before remote_before remote_after log rc after
  before="$(sha HEAD)"
  log="${LOG_DIR}/update-$(date '+%Y%m%d-%H%M%S').log"
  echo "[$(now)] 예약 업데이트 확인 시작" | tee -a "$log"

  if ! canonical_origin_config; then
    write_status "ORIGIN_MISMATCH_HOLD" "새 공식 GitHub origin 확인 실패; 기존 코드·원격 ref 유지" "$before" "unknown"
    echo "[안전] 새 공식 저장소와 origin 설정이 불일치하여 예약 fetch를 중단합니다." >&2
    return 12
  fi

  if ! git fetch "$OFFICIAL_HTTPS" refs/heads/main:refs/remotes/origin/main >>"$log" 2>&1; then
    write_status "FETCH_FAILED" "공식 main 확인 실패; 현재 정상 버전 유지" "$before" "unknown"
    echo "[경고] 공식 main 확인 실패. 현재 버전을 유지합니다."
    return 1
  fi

  remote_before="$(sha origin/main)"
  if [ "$before" = "$remote_before" ]; then
    write_status "UP_TO_DATE" "이미 최신 main" "$before" "$remote_before"
    echo "[OK] 이미 최신 main입니다: ${before:0:12}"
    return 0
  fi

  echo "[안내] 새 main 감지: ${before:0:12} -> ${remote_before:0:12}" | tee -a "$log"
  set +e
  TCG_UPDATE_ONLY=1 bash "$ROOT/ANDROID_UPDATE_AND_START.sh" >>"$log" 2>&1
  rc=$?
  set -e

  after="$(sha HEAD)"
  remote_after="$(sha origin/main)"

  if [ "$rc" -eq 0 ] && [ "$after" = "$remote_after" ]; then
    if [ "$remote_before" != "$remote_after" ]; then
      write_status "UPDATED" "업데이트 중 main 전진 감지; 최종 검증본까지 반영" "$after" "$remote_after"
    else
      write_status "UPDATED" "검증된 main 코드 업데이트 성공; 실행 중 서버는 다음 재시작부터 새 코드 사용" "$after" "$remote_after"
    fi
    echo "[OK] 최신 검증본으로 업데이트했습니다: ${after:0:12}"
    return 0
  fi

  if [ "$rc" -eq 0 ] && [ "$after" = "$before" ] && [ "$before" != "$remote_after" ] && [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    write_status "LOCAL_CHANGES_HOLD" "로컬 변경 보호로 자동 업데이트 보류; 기존 코드 유지" "$after" "$remote_after"
    echo "[안내] 로컬 변경 보호로 업데이트를 보류했습니다: ${after:0:12}"
    return 0
  fi

  if [ "$rc" -eq 0 ]; then
    write_status "POSTCHECK_MISMATCH" "업데이터 종료 후 HEAD와 검증된 origin/main 불일치" "$after" "$remote_after"
    echo "[경고] 업데이트 후 일치 검증 실패. 로그: $log" >&2
    return 4
  fi

  write_status "UPDATE_FAILED" "안전 업데이트 실패; 현재 상태와 로그 확인 필요" "$after" "$remote_after"
  echo "[경고] 안전 업데이트가 완료되지 않았습니다. 로그: $log" >&2
  return "$rc"
}

stop_verified_loop_process() {
  local owner="$1" attempt
  if ! pid_matches_mode "$owner" "boot-loop"; then
    return 0
  fi

  kill "$owner" 2>/dev/null || true
  for attempt in 1 2 3 4 5; do
    if ! pid_matches_mode "$owner" "boot-loop"; then
      return 0
    fi
    sleep 1
  done

  # TERM/HUP를 무시하거나 Android가 정지시킨 verified boot-loop만 마지막으로
  # 강제 종료한다. PID 재사용 사고를 막기 위해 KILL 직전에도 identity를 재검증한다.
  if pid_matches_mode "$owner" "boot-loop"; then
    echo "[경고] 예약 업데이트 루프가 TERM에 응답하지 않아 verified PID를 강제 종료합니다(PID $owner)." >&2
    kill -KILL "$owner" 2>/dev/null || true
  fi
  for attempt in 1 2 3 4 5; do
    if ! pid_matches_mode "$owner" "boot-loop"; then
      return 0
    fi
    sleep 1
  done

  echo "[오류] verified 예약 업데이트 루프를 종료하지 못했습니다(PID $owner)." >&2
  return 8
}

start_loop_if_needed() {
  local owner="" owner_version="" loop_log="${LOG_DIR}/boot-loop.log"
  owner="$(read_boot_loop_pid)"
  case "$owner" in ''|*[!0-9]*) owner="" ;; esac
  owner_version="$(read_boot_loop_version)"

  if [ -n "$owner" ] && pid_matches_mode "$owner" "boot-loop"; then
    if [ "$owner_version" = "$SCHEDULER_VERSION" ]; then
      if ! heartbeat_is_stale; then
        echo "[OK] 예약 업데이트 루프 실행 중(PID $owner, $SCHEDULER_VERSION)"
        return 0
      fi
      echo "[경고] 예약 heartbeat가 예정시각+${HEARTBEAT_STALE_GRACE_SECONDS}초를 지나 stale입니다. verified 루프를 자동 교체합니다(PID $owner)." >&2
      stop_verified_loop_process "$owner" || return $?
    else
      echo "[안내] 구형 예약 루프를 현재 23:00 KST 스케줄로 교체합니다(PID $owner, version=$owner_version)."
      stop_verified_loop_process "$owner" || return $?
    fi
  elif [ -n "$owner" ]; then
    echo "[안내] 기록된 PID가 예약 루프가 아니므로 종료하지 않고 오래된 상태만 폐기합니다: $owner"
  fi

  rm -f "$BOOT_LOOP_PID_FILE" 2>/dev/null || true
  nohup bash "$ROOT/TABLET_SCHEDULED_UPDATE.sh" boot-loop >>"$loop_log" 2>&1 </dev/null &
  owner=$!
  sleep 1
  if pid_matches_mode "$owner" "boot-loop" \
     && [ "$(read_boot_loop_pid)" = "$owner" ] \
     && [ "$(read_boot_loop_version)" = "$SCHEDULER_VERSION" ]; then
    echo "[OK] 예약 업데이트 루프 자동 시작(PID $owner, $SCHEDULER_VERSION)"
    return 0
  fi
  if pid_matches_mode "$owner" "boot-loop"; then
    kill "$owner" 2>/dev/null || true
  fi
  rm -f "$BOOT_LOOP_PID_FILE" 2>/dev/null || true
  echo "[오류] 예약 업데이트 루프 자동 시작 검증 실패. 로그: $loop_log" >&2
  return 7
}

install_schedule() {
  mkdir -p "$BOOT_DIR"
  cat >"$BOOT_FILE" <<EOF_BOOT
#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
ROOT=$(printf '%q' "$ROOT")
exec bash "\$ROOT/TABLET_SCHEDULED_UPDATE.sh" boot-loop
EOF_BOOT
  chmod 700 "$BOOT_FILE"
  if [ ! -x "$BOOT_FILE" ] || ! grep -Fq 'TABLET_SCHEDULED_UPDATE.sh" boot-loop' "$BOOT_FILE"; then
    echo "[오류] 태블릿 예약 업데이트 부팅 스크립트 설치 검증 실패" >&2
    return 6
  fi
  echo "[OK] 태블릿 기능 업데이트 예약 설치: 매일 ${SCHEDULE_HOUR}:${SCHEDULE_MINUTE} KST 확인"
  start_loop_if_needed
  echo "[안내] 즉시 동기화가 필요할 때만: bash main update-now"
}

ensure_schedule() {
  local boot_state
  if [ ! -x "$BOOT_FILE" ] || ! grep -Fq 'TABLET_SCHEDULED_UPDATE.sh" boot-loop' "$BOOT_FILE" 2>/dev/null; then
    echo "[안내] 예약 업데이트 부팅 스크립트가 없거나 구형이라 자동 복구합니다."
    install_schedule
  else
    start_loop_if_needed
  fi
  boot_state="$(termux_boot_state)"
  case "$boot_state" in
    detected)
      echo "[OK] Termux:Boot 감지 · 매일 23:00 KST 기능 업데이트 확인 준비 완료"
      return 0
      ;;
    not-detected)
      echo "[경고] Termux:Boot 앱을 감지하지 못했습니다. 현재 세션 루프는 실행하지만 재부팅 후 자동 main 확인은 HOLD입니다." >&2
      return 5
      ;;
    *)
      echo "[경고] Termux:Boot 설치 상태를 판별할 수 없습니다. 현재 세션 루프는 실행하지만 재부팅 후 자동 main 확인은 REVIEW_PENDING입니다." >&2
      return 5
      ;;
  esac
}

automation_tick() {
  local config="$HOME/.local/state/tcg-grader/automation/config.json"
  [ -f "$config" ] || return 0
  (
    cd "$ROOT" || exit 1
    python -m execution.tablet_local_automation tick
  ) >/dev/null 2>/dev/null || true
}

boot_loop() {
  local owner="" owner_version="" wait_seconds next_target started_at cycle_epoch elapsed
  owner="$(read_boot_loop_pid)"
  case "$owner" in ''|*[!0-9]*) owner="" ;; esac
  owner_version="$(read_boot_loop_version)"

  if [ -n "$owner" ] && [ "$owner" != "$$" ] && pid_matches_mode "$owner" "boot-loop"; then
    if [ "$owner_version" = "$SCHEDULER_VERSION" ]; then
      echo "[안내] 현재 버전 예약 업데이트 루프가 이미 실행 중입니다(PID $owner)."
      return 0
    fi
    echo "[안내] 부팅 중 구형 예약 루프를 교체합니다(PID $owner, version=$owner_version)."
    stop_verified_loop_process "$owner" || return $?
  elif [ -n "$owner" ] && [ "$owner" != "$$" ]; then
    echo "[안내] 예약 PID가 다른 프로세스를 가리켜 상태만 폐기합니다: $owner"
  fi

  write_boot_loop_identity "$$"
  trap cleanup_boot_loop_pid EXIT
  trap 'exit 0' INT TERM HUP
  started_at="$(now)"
  write_boot_heartbeat "$started_at"
  while true; do
    cycle_epoch="$(date +%s)"
    wait_seconds="$(seconds_until_next_run)" || {
      echo "[경고] 다음 23:00 KST 계산 실패; 60초 후 재시도" >&2
      sleep 60
      continue
    }
    automation_tick
    elapsed=$(( $(date +%s) - cycle_epoch ))
    wait_seconds=$(( wait_seconds - elapsed ))
    [ "$wait_seconds" -ge 0 ] || wait_seconds=0
    next_target="$(next_run_kst)" || next_target="unknown"
    if [ ! -f "$HOME/.local/state/tcg-grader/automation/config.json" ] || [ "$wait_seconds" -le 60 ]; then
      echo "[$(now)] 다음 기능 업데이트 확인: ${next_target} (KST)"
    fi
    if [ -f "$HOME/.local/state/tcg-grader/automation/config.json" ] && [ "$wait_seconds" -gt 60 ]; then
      sleep 60 || true
      write_boot_heartbeat "$started_at"
      continue
    fi
    sleep "$wait_seconds" || true
    bash "$ROOT/TABLET_SCHEDULED_UPDATE.sh" run || true
    write_boot_heartbeat "$started_at"
  done
}

remove_schedule() {
  local owner=""
  owner="$(read_boot_loop_pid)"
  case "$owner" in ''|*[!0-9]*) owner="" ;; esac
  if [ -n "$owner" ] && pid_matches_mode "$owner" "boot-loop"; then
    stop_verified_loop_process "$owner" || true
  elif [ -n "$owner" ]; then
    echo "[안내] 기록된 PID가 예약 루프가 아니므로 종료 신호를 보내지 않습니다: $owner"
  fi
  rm -f "$BOOT_LOOP_PID_FILE" "$BOOT_FILE"
  echo "[OK] 태블릿 예약 업데이트를 제거했습니다."
}

show_status() {
  local boot_state loop_state="not-running" owner="" owner_version=""
  boot_state="$(termux_boot_state)"
  owner="$(read_boot_loop_pid)"
  case "$owner" in ''|*[!0-9]*) owner="" ;; esac
  owner_version="$(read_boot_loop_version)"
  if [ -n "$owner" ] && pid_matches_mode "$owner" "boot-loop"; then
    if [ "$owner_version" = "$SCHEDULER_VERSION" ]; then
      if heartbeat_is_stale; then
        loop_state="stale-heartbeat:$owner"
      else
        loop_state="running:$owner"
      fi
    else
      loop_state="stale-version:$owner:$owner_version"
    fi
  elif [ -n "$owner" ]; then
    loop_state="stale-pid:$owner"
  fi
  echo "현재 HEAD: $(sha HEAD)"
  if [ -f "$STATUS_FILE" ]; then
    cat "$STATUS_FILE"
  else
    echo "예약 업데이트 실행 기록이 없습니다."
  fi
  if [ -x "$BOOT_FILE" ] && grep -Fq 'TABLET_SCHEDULED_UPDATE.sh" boot-loop' "$BOOT_FILE" 2>/dev/null; then
    echo "SCHEDULE=installed"
  else
    echo "SCHEDULE=not-installed"
  fi
  echo "SCHEDULER_VERSION=$SCHEDULER_VERSION"
  echo "UPDATE_SCHEDULE=DAILY_${SCHEDULE_HOUR}:${SCHEDULE_MINUTE}_KST"
  echo "NEXT_RUN_KST=$(next_run_kst 2>/dev/null || echo unknown)"
  echo "BOOT_LOOP=$loop_state"
  echo "TERMUX_BOOT=$boot_state"
  if [ -f "$BOOT_HEARTBEAT_FILE" ]; then
    cat "$BOOT_HEARTBEAT_FILE"
  else
    echo "BOOT_LOOP_HEARTBEAT=not-seen"
  fi
  if [ -f "$AUTONOMY_STATUS_FILE" ]; then
    cat "$AUTONOMY_STATUS_FILE"
  else
    echo "AUTONOMY_STATUS=not-run"
  fi
  if [ -f "$LEARNING_STATUS_FILE" ]; then
    cat "$LEARNING_STATUS_FILE"
  else
    echo "LEARNING_STATUS=not-recorded"
  fi
}

run_and_reconcile_schedule() {
  local rc=0 autonomy_rc=0
  run_update || rc=$?
  # Run one bounded autonomy cycle on every scheduled 23:00 check, including
  # UP_TO_DATE days. This makes verified market/runtime evidence actionable
  # without granting source-code, arbitrary-command or Git write authority.
  run_autonomy_cycle || autonomy_rc=$?
  capture_learning_status || echo "[경고] 학습 준비 상태 기록 실패; 원래 실행 결과 유지" >&2
  # Bootstrap migration path: an old hourly parent loop invokes this new on-disk
  # run command after a code update. Re-ensuring here safely replaces that
  # verified old loop with the current daily 23:00 scheduler.
  ensure_schedule || true
  if [ "$rc" -ne 0 ]; then
    return "$rc"
  fi
  return "$autonomy_rc"
}

case "${1:-status}" in
  run|now) run_and_reconcile_schedule ;;
  install) install_schedule ;;
  ensure) ensure_schedule ;;
  boot-loop) boot_loop ;;
  remove|uninstall) remove_schedule ;;
  status) show_status ;;
  *) echo "사용법: bash TABLET_SCHEDULED_UPDATE.sh [install|ensure|run|status|remove]" >&2; exit 2 ;;
esac
