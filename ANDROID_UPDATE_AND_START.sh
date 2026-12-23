#!/data/data/com.termux/files/usr/bin/bash
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"
if [ -n "${TCG_REPO_DIR:-}" ] && [ -d "${TCG_REPO_DIR}/.git" ]; then
  cd "$TCG_REPO_DIR"
elif [ -n "$SCRIPT_DIR" ]; then
  cd "$SCRIPT_DIR"
fi

# Safe tablet updater. Device-local ignored learning/photos are never reset.
# Tracked runtime JSON may change while the server is running. Before a fast-
# forward those known runtime files are snapshotted, restored to the tracked
# baseline, then the checkout advances to the verified official main. A remotely
# bootstrapped copy of this updater is also recognized as safe so an old tablet
# can repair the updater itself without being trapped by its own local modification.
UPDATE_LOCK_DIR=".tcg_android_update.lock"
UPDATE_LOCK_PID="$UPDATE_LOCK_DIR/pid"
RUNTIME_BACKUP_DIR=".tcg_runtime_preserved"
SELF_PATH="ANDROID_UPDATE_AND_START.sh"
OFFICIAL_REPO="skdms24/TCG"
OFFICIAL_HTTPS="https://github.com/skdms24/TCG.git"
TARGET_MAIN_SHA="${TCG_TARGET_MAIN_SHA:-}"

# Normal/manual updates still follow the latest origin/main. The Drive sync may
# pin an exact manifest SHA so a merge that lands between package production and
# tablet pickup cannot make code jump past the package and then fail exact-match.
if [ -n "$TARGET_MAIN_SHA" ]; then
  if [ "${#TARGET_MAIN_SHA}" -ne 40 ]; then
    echo "[안전] TCG_TARGET_MAIN_SHA 길이가 올바르지 않아 업데이트를 중단합니다."
    exit 2
  fi
  case "$TARGET_MAIN_SHA" in
    *[!0-9a-f]*)
      echo "[안전] TCG_TARGET_MAIN_SHA 형식이 올바르지 않아 업데이트를 중단합니다."
      exit 2
      ;;
  esac
fi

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

verify_remote_candidate() {
  candidate_sha="${1:-}"
  [ -n "$candidate_sha" ] || return 1
  verify_base="${TMPDIR:-${PREFIX:-/tmp}/tmp}"
  mkdir -p "$verify_base" 2>/dev/null || return 1
  verify_dir="$(mktemp -d "$verify_base/tcg-main-verify.XXXXXX")" || return 1
  if ! git worktree add --detach --quiet "$verify_dir" "$candidate_sha"; then
    rm -rf "$verify_dir" 2>/dev/null || true
    return 1
  fi
  (
    cd "$verify_dir" || exit 1
    TCG_FINAL_SKIP_HEAD_MATCH=1 TCG_CANDIDATE_PREFLIGHT=1 bash VERIFY_TABLET_FINAL.sh
  )
  verify_rc=$?
  cleanup_rc=0
  git worktree remove --force "$verify_dir" >/dev/null 2>&1 || cleanup_rc=1
  git worktree prune >/dev/null 2>&1 || true
  rm -rf "$verify_dir" 2>/dev/null || true
  [ "$cleanup_rc" = "0" ] || return 1
  return "$verify_rc"
}

cleanup_update_lock() {
  rm -rf "$UPDATE_LOCK_DIR" 2>/dev/null || true
}

acquire_update_lock() {
  if mkdir "$UPDATE_LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "$$" > "$UPDATE_LOCK_PID"
    return 0
  fi
  old_pid=""
  if [ -r "$UPDATE_LOCK_PID" ]; then
    old_pid="$(cat "$UPDATE_LOCK_PID" 2>/dev/null || true)"
  fi
  case "$old_pid" in
    ''|*[!0-9]*) old_pid="" ;;
  esac
  if [ -n "$old_pid" ] && kill -0 "$old_pid" 2>/dev/null; then
    echo "[OK] Android 업데이트 작업이 이미 실행 중입니다(PID $old_pid)."
    exit 0
  fi
  rm -rf "$UPDATE_LOCK_DIR" 2>/dev/null || true
  mkdir "$UPDATE_LOCK_DIR" 2>/dev/null || {
    echo "[안내] 업데이트 잠금을 만들 수 없어 현재 버전으로 서버를 시작합니다."
    return 1
  }
  printf '%s\n' "$$" > "$UPDATE_LOCK_PID"
}

is_runtime_path() {
  case "$1" in
    tcg_live_data.json|releases.json|market_watch.json|market_prices.json|tcg_game_registry.json|promo_events.json|purchase_sources.json|purchase_signals.json|social_stock_signals.json|exchange_rates.json|grading_company_updates.json|graded_photo_candidates.json|supplementary_candidates.json|social_event_candidates.json|social_source_registry.json|web_discovery_candidates.json|link_health_report.json|auto_update_report.json|auto_update_issues.json|auto_repair_memory.json|adaptive_collection_stats.json|adaptive_collection_stats.json.bak|verified_certifications.json|learning_store.json|vision_self_learning_report.json|vision_calibration.json|ebay_grader_candidates.json|card_identity_learning.json|source_collection_stats.json|source_collection_stats.json.bak|precollect_status.json|graded_photo_reference_learning.json|library_verified_slab_references.json|graded_photo_source_learning.json|verified_slab_raw_learning_v155.json|verified_slab_training_archive.json|event_gap_learning.json|existing_photo_revalidation_v160.json|manual_collected_pair_queue.json|manual_official_proof_references.json|market_public_crosscheck_state.json|pending_official_candidate_rejections.json|box_hit_market_candidates.json|box_hit_market_learning.json|collector_self_heal_memory.json|graded_file_learning_report.json|graded_photo_official_cache.json|release_history_progress.json|manual_event_evidence.json|release_parser_learning.json)
      return 0 ;;
    *) return 1 ;;
  esac
}

append_line() {
  current="$1"
  value="$2"
  if [ -n "$current" ]; then
    printf '%s\n%s' "$current" "$value"
  else
    printf '%s' "$value"
  fi
}

restore_runtime_snapshot() {
  snapshot="$1"
  manifest="$snapshot/manifest.tsv"
  # A missing/tampered manifest is a restore failure, never a successful no-op.
  [ -d "$snapshot" ] && [ ! -L "$snapshot" ] || return 1
  [ -f "$manifest" ] && [ ! -L "$manifest" ] || return 1
  restore_ok=1
  while IFS='|' read -r kind changed; do
    [ -n "$changed" ] || continue
    # The manifest is local state. Even if it is corrupted or replaced, it may
    # never make the updater overwrite/delete files outside the runtime allowlist.
    if ! is_runtime_path "$changed"; then
      restore_ok=0
      continue
    fi
    if [ "$kind" = "FILE" ]; then
      source_file="$snapshot/files/$changed"
      if [ -L "$source_file" ] || [ ! -f "$source_file" ]; then
        restore_ok=0
        continue
      fi
      restore_tmp=".${changed}.tcg-restore.$$"
      rm -f "$restore_tmp" 2>/dev/null || restore_ok=0
      if cp -p "$source_file" "$restore_tmp" 2>/dev/null; then
        # mv replaces a destination symlink itself instead of following it,
        # closing the rm+cp symlink race window on the restored runtime file.
        mv -f "$restore_tmp" "$changed" 2>/dev/null || restore_ok=0
      else
        restore_ok=0
      fi
      rm -f "$restore_tmp" 2>/dev/null || true
    elif [ "$kind" = "DELETED" ]; then
      rm -f "$changed" 2>/dev/null || restore_ok=0
    else
      restore_ok=0
    fi
  done < "$manifest"
  [ "$restore_ok" = "1" ]
}

backup_and_normalize_runtime() {
  runtime_paths="$1"
  remote_short="$2"
  snapshot=""
  [ -n "$runtime_paths" ] || return 0

  stamp="$(date +%Y%m%d_%H%M%S 2>/dev/null || date +%s)"
  if [ -L "$RUNTIME_BACKUP_DIR" ]; then
    echo "[안전] 런타임 보존 폴더가 심볼릭 링크라 업데이트를 중단합니다."
    return 1
  fi
  mkdir -p "$RUNTIME_BACKUP_DIR" || return 1
  snapshot="$(mktemp -d "$RUNTIME_BACKUP_DIR/${stamp}_${before}_to_${remote_short}_XXXXXX")" || return 1
  mkdir -p "$snapshot/files" || return 1
  : > "$snapshot/manifest.tsv"
  printf 'from=%s\nto=%s\ncreated_at=%s\n' "$before" "$remote_short" "$stamp" > "$snapshot/meta.txt"

  snapshot_ok=1
  while IFS= read -r changed; do
    [ -n "$changed" ] || continue
    if [ -L "$changed" ]; then
      echo "[안전] 런타임 추적파일이 심볼릭 링크라 백업/업데이트를 중단합니다: $changed"
      snapshot_ok=0
      continue
    elif [ -e "$changed" ]; then
      mkdir -p "$snapshot/files/$(dirname "$changed")" || snapshot_ok=0
      cp -p "$changed" "$snapshot/files/$changed" || snapshot_ok=0
      printf 'FILE|%s\n' "$changed" >> "$snapshot/manifest.tsv"
    else
      printf 'DELETED|%s\n' "$changed" >> "$snapshot/manifest.tsv"
    fi
  done <<EOF
$runtime_paths
EOF

  if [ "$snapshot_ok" != "1" ]; then
    echo "[안전] 로컬 런타임 자료 백업에 실패하여 업데이트를 중단합니다."
    return 1
  fi

  echo "[OK] 로컬 런타임 변경 백업 완료: $snapshot"
  while IFS= read -r changed; do
    [ -n "$changed" ] || continue
    if ! git restore --worktree --source=HEAD -- "$changed"; then
      echo "[안전] $changed 기준복원 실패 · 원본 자료를 되돌리고 업데이트를 중단합니다."
      if ! restore_runtime_snapshot "$snapshot"; then
        fatal_restore_error=1
      fi
      return 1
    fi
  done <<EOF
$runtime_paths
EOF
  return 0
}

LOCKED=0
UPDATE_LOCK_AVAILABLE=0
if acquire_update_lock; then
  LOCKED=1
  UPDATE_LOCK_AVAILABLE=1
fi
trap '[ "${LOCKED:-0}" = "1" ] && cleanup_update_lock || true' EXIT INT TERM

before="local"
after="local"
updated=0
snapshot=""
fatal_restore_error=0

if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git config --local core.fileMode false >/dev/null 2>&1 || true

  before="$(git rev-parse --short=8 HEAD 2>/dev/null || echo local)"
  branch="$(git branch --show-current 2>/dev/null || true)"
  can_update=1
  remote_ready=0
  target_head=""
  runtime_dirty_paths=""
  bootstrap_dirty_paths=""

  if [ "${UPDATE_LOCK_AVAILABLE:-0}" != "1" ]; then
    echo "[안내] 업데이트 잠금이 없어 원격 업데이트를 건너뜁니다. 현재 검증된 로컬 버전으로 시작합니다."
    can_update=0
  elif [ "$branch" != "main" ]; then
    echo "[안내] 현재 브랜치가 main이 아닙니다(${branch:-detached}). 자동 업데이트는 건너뜁니다."
    can_update=0
  elif ! git diff --cached --quiet --ignore-submodules --; then
    echo "[안전] staged 변경이 있어 자동 업데이트를 건너뜁니다. 사용자가 준비한 변경은 자동으로 건드리지 않습니다."
    can_update=0
  fi

  if [ "$can_update" = "1" ]; then
    origin_url="$(git remote get-url origin 2>/dev/null || true)"
    if ! canonical_origin_config; then
      echo "[안전] origin 원격 저장소가 공식 TCG 저장소($OFFICIAL_REPO)가 아닙니다."
      echo "       원격 코드는 받지 않고 현재 검증된 로컬 버전으로 시작합니다."
      if [ "${TCG_UPDATE_ONLY:-0}" = "1" ] || [ -n "$TARGET_MAIN_SHA" ]; then
        exit 12
      fi
      can_update=0
    fi
  fi

  if [ "$can_update" = "1" ]; then
    echo "[업데이트] 공식 GitHub main 최신 상태를 확인합니다..."
    # Fetch from the pinned canonical repository URL, not a mutable local remote.
    # Do not use --prune here: when fetching from a raw URL into origin/main,
    # Git can prune refs/remotes/origin/main itself and leave origin/HEAD dangling.
    # The explicit refspec also recreates origin/main after an older buggy run.
    if git fetch "$OFFICIAL_HTTPS" refs/heads/main:refs/remotes/origin/main; then
      remote_ready=1
    else
      echo "[안내] 네트워크/GitHub 연결 문제로 업데이트 확인을 건너뜁니다. 현재 버전으로 시작합니다."
      can_update=0
    fi
  fi

  if [ "$can_update" = "1" ] && [ "$remote_ready" = "1" ]; then
    local_head_candidate="$(git rev-parse HEAD 2>/dev/null || true)"
    remote_head="$(git rev-parse origin/main 2>/dev/null || true)"
    target_head="$remote_head"

    if [ -n "$TARGET_MAIN_SHA" ]; then
      # A shallow tablet may not yet have the manifest commit object even though
      # it is an ancestor of the fetched main. Deepen only when required.
      if ! git cat-file -e "${TARGET_MAIN_SHA}^{commit}" 2>/dev/null; then
        git fetch --deepen=128 "$OFFICIAL_HTTPS" refs/heads/main:refs/remotes/origin/main >/dev/null 2>&1 || true
        remote_head="$(git rev-parse origin/main 2>/dev/null || true)"
      fi
      if ! git cat-file -e "${TARGET_MAIN_SHA}^{commit}" 2>/dev/null; then
        echo "[안전] manifest main SHA를 공식 main 이력에서 찾을 수 없습니다: $TARGET_MAIN_SHA"
        can_update=0
      elif [ -z "$remote_head" ] || ! git merge-base --is-ancestor "$TARGET_MAIN_SHA" "$remote_head"; then
        echo "[안전] manifest main SHA가 현재 공식 main의 조상이 아닙니다. 강제/다운그레이드는 하지 않습니다."
        can_update=0
      elif [ -z "$local_head_candidate" ] || ! git merge-base --is-ancestor "$local_head_candidate" "$TARGET_MAIN_SHA"; then
        echo "[안전] 현재 태블릿 HEAD에서 manifest SHA로 fast-forward할 수 없습니다. 강제 reset은 하지 않습니다."
        can_update=0
      else
        target_head="$TARGET_MAIN_SHA"
        echo "[OK] Drive manifest가 지정한 검증 main SHA로 업데이트 대상을 고정합니다: ${TARGET_MAIN_SHA}"
      fi
    fi

    if [ "$can_update" = "1" ] && [ -n "$target_head" ] && [ "$local_head_candidate" != "$target_head" ]; then
      echo "[검증] 새 GitHub main을 임시 worktree에서 먼저 검사합니다..."
      if [ -n "$TARGET_MAIN_SHA" ]; then
        if verify_remote_candidate "$TARGET_MAIN_SHA"; then
          echo "[OK] manifest 지정 GitHub main 사전검사 통과. 실제 태블릿 코드에 반영합니다."
        else
          echo "[안전] manifest 지정 GitHub main 사전검사 실패. 현재 정상 로컬 버전을 유지합니다."
          can_update=0
        fi
      elif verify_remote_candidate "$remote_head"; then
        echo "[OK] 새 GitHub main 사전검사 통과. 실제 태블릿 코드에 반영합니다."
      else
        echo "[안전] 새 GitHub main 사전검사 실패. 현재 정상 로컬 버전을 유지하고 서버를 시작합니다."
        can_update=0
      fi
    fi
  fi

  if [ "$can_update" = "1" ] && [ "$remote_ready" = "1" ]; then
    dirty_paths="$(git diff --name-only --ignore-submodules --)"
    unsafe_paths=""
    if [ -n "$dirty_paths" ]; then
      while IFS= read -r changed; do
        [ -z "$changed" ] && continue
        if is_runtime_path "$changed"; then
          runtime_dirty_paths="$(append_line "$runtime_dirty_paths" "$changed")"
        elif [ "$changed" = "$SELF_PATH" ] && git diff --quiet origin/main -- "$changed"; then
          bootstrap_dirty_paths="$(append_line "$bootstrap_dirty_paths" "$changed")"
        else
          unsafe_paths="${unsafe_paths}${unsafe_paths:+, }$changed"
        fi
      done <<EOF
$dirty_paths
EOF
    fi

    if [ -n "$unsafe_paths" ]; then
      echo "[안전] 코드/설정 추적파일에 로컬 수정이 있어 자동 업데이트를 건너뜁니다: $unsafe_paths"
      can_update=0
    fi
    if [ -n "$runtime_dirty_paths" ]; then
      echo "[안전] 정상 수집/학습으로 변경된 런타임 JSON만 감지했습니다. 기존 학습 JSON을 복원하지 않고 원격 변경을 검사합니다."
    fi
    if [ -n "$bootstrap_dirty_paths" ]; then
      echo "[OK] 원격 main과 동일한 Android 업데이트 스크립트를 감지했습니다. 자기복구용 변경으로 안전하게 인정합니다."
    fi
  fi

  if [ "$can_update" = "1" ] && [ "$remote_ready" = "1" ]; then
    local_head="$(git rev-parse HEAD 2>/dev/null || true)"
    remote_head="$(git rev-parse origin/main 2>/dev/null || true)"
    merge_head="$remote_head"
    if [ -n "$TARGET_MAIN_SHA" ]; then
      merge_head="$TARGET_MAIN_SHA"
    fi
    if [ -n "$merge_head" ] && [ "$local_head" != "$merge_head" ]; then
      # V1011: Never normalize live tracked learning files to the Git baseline.
      # A fast-forward can safely keep dirty runtime JSON *only* when the
      # incoming commit does not change those exact tracked paths.
      if ! git merge-base --is-ancestor "$local_head" "$merge_head"; then
        echo "[안전] 로컬/원격 Git 계보가 fast-forward 불가합니다. 기존 학습자료와 이력을 보존합니다."
        can_update=0
      fi
      if [ "$can_update" = "1" ] && [ -n "$runtime_dirty_paths" ]; then
        while IFS= read -r changed; do
          [ -n "$changed" ] || continue
          if [ -L "$changed" ]; then
            echo "[안전] 학습 JSON이 심볼릭 링크이므로 업데이트를 중단합니다: $changed"
            can_update=0
            break
          elif ! git diff --quiet "$local_head" "$merge_head" -- "$changed"; then
            echo "[안전] 새 main에서 변경된 학습 JSON과 로컬 자료가 충돌할 수 있습니다: $changed"
            echo "[안전] 자동 교체/복원을 하지 않습니다. 별도 데이터 마이그레이션 검토가 필요합니다."
            can_update=0
            break
          fi
        done <<EOF
$runtime_dirty_paths
EOF
      fi
      if [ "$can_update" = "1" ] && [ -n "$runtime_dirty_paths" ]; then
        echo "[OK] 원격 main의 해당 JSON 내용은 기존 HEAD와 동일합니다. 로컬 학습자료를 수정하지 않고 코드 fast-forward를 시도합니다."
      fi

      if [ "$can_update" = "1" ] && [ -n "$bootstrap_dirty_paths" ]; then
        while IFS= read -r changed; do
          [ -n "$changed" ] || continue
          if ! git restore --worktree --source=HEAD -- "$changed"; then
            echo "[안전] 자기복구 스크립트 기준복원 실패로 업데이트를 중단합니다: $changed"
            can_update=0
            break
          fi
        done <<EOF
$bootstrap_dirty_paths
EOF
      fi

      if [ "$can_update" = "1" ]; then
        merge_ok=0
        if [ -n "$TARGET_MAIN_SHA" ]; then
          if git merge --ff-only --no-overwrite-ignore "$TARGET_MAIN_SHA"; then
            merge_ok=1
          fi
        elif git merge --ff-only --no-overwrite-ignore origin/main; then
          merge_ok=1
        fi
        if [ "$merge_ok" = "1" ]; then
          updated=1
          if [ -n "$runtime_dirty_paths" ]; then
            echo "[OK] 기존 추적 런타임 JSON의 로컬 변경을 유지한 채 코드만 fast-forward했습니다."
            echo "[OK] Git 기준값으로 복원하거나 기존 학습 JSON을 덮어쓰지 않았습니다."
          fi
          if [ -n "$bootstrap_dirty_paths" ]; then
            echo "[OK] Android 업데이트 스크립트 자기복구 완료. 이후 업데이트는 일반 실행으로 처리됩니다."
          fi
        else
          echo "[안전] main fast-forward 실패. 보존한 로컬 런타임 자료를 원래 상태로 복원합니다."
          if [ -n "$snapshot" ] && ! restore_runtime_snapshot "$snapshot"; then
            echo "[오류] fast-forward 실패 후 런타임 보존본 복원까지 실패했습니다."
            fatal_restore_error=1
          fi
          if [ -n "$bootstrap_dirty_paths" ]; then
            git restore --worktree --source=origin/main -- "$SELF_PATH" 2>/dev/null || true
          fi
        fi
      fi
    else
      if [ -n "$TARGET_MAIN_SHA" ]; then
        echo "[OK] 이미 manifest 지정 main입니다."
      else
        echo "[OK] 이미 최신 main입니다."
      fi
    fi
  fi

  after="$(git rev-parse --short=8 HEAD 2>/dev/null || echo local)"
fi

if [ "$updated" = "1" ]; then
  echo "[OK] Android 코드 업데이트 완료: $before -> $after"
else
  echo "[OK] Android 실행 빌드: $after"
fi

if [ "$fatal_restore_error" = "1" ]; then
  echo "[오류] 로컬 런타임 자료를 안전하게 복원하지 못해 서버 시작을 중단합니다. 보존본을 확인하세요."
  exit 2
fi

# A manifest-pinned update is successful only at the exact requested commit.
# Never report success after a skipped update, later tip merge, or local divergence.
if [ -n "$TARGET_MAIN_SHA" ]; then
  final_exact_head="$(git rev-parse HEAD 2>/dev/null || true)"
  if [ "${remote_ready:-0}" != "1" ] || [ "${can_update:-0}" != "1" ] || [ "$final_exact_head" != "$TARGET_MAIN_SHA" ]; then
    echo "[HOLD] manifest 지정 main SHA에 도달하지 못했습니다: local=${final_exact_head:-없음} expected=$TARGET_MAIN_SHA"
    exit 2
  fi
fi

if [ ! -s "START_TCG_UPDATER_ANDROID.sh" ]; then
  echo "[오류] START_TCG_UPDATER_ANDROID.sh 파일이 없습니다."
  exit 1
fi

if [ "${LOCKED:-0}" = "1" ]; then
  cleanup_update_lock
  LOCKED=0
fi

if [ "${TCG_UPDATE_ONLY:-0}" = "1" ]; then
  echo "[OK] Android 안전 업데이트 전용 모드 완료. 서버 시작은 생략합니다."
  exit 0
fi

exec bash START_TCG_UPDATER_ANDROID.sh