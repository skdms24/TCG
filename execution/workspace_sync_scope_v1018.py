"""Explain only the two exact watched V1018 descendants; never suppress unknown paths."""
from execution.workspace_review_successor_v1018 import validate_workspace_review_v1018
TRAINING_FIX_PATHS=frozenset((
    'execution/tablet_image_training.py',
    'execution/tests/test_tablet_image_training.py',
))


def reviewed_training_fix_scope(paths, *, source):
    """Explain only the already-pinned grading source and its regression."""
    requested=set(paths)&TRAINING_FIX_PATHS
    if not requested:
        return set()
    from execution.feature_fix_successor_20261205 import reviewed_fix_paths
    return set(reviewed_fix_paths(requested, source=source))


PATHS=frozenset(('index.html','verify_browser_runtime.js'))
def reviewed_workspace_scope_v1018(paths, *, source=None):
    result=set(paths)&PATHS
    for name in result:
        assert validate_workspace_review_v1018(name)
    # Existing callers retain their original V1018 checks. The new source
    # coverage is independently proven, not added to the workspace allowlist.
    from execution.precollect_boundary_successor_20261129 import reviewed_precollect_paths
    if source is None:
        return result
    from execution.tablet_tool_recovery_successor_20261127 import (
        WORKSPACE_SCHEDULER_SOURCES, validate_scheduler_cutover,
    )
    scheduler = 'TABLET_SCHEDULED_UPDATE.sh'
    if scheduler in paths and source in WORKSPACE_SCHEDULER_SOURCES:
        if validate_scheduler_cutover(source):
            result.add(scheduler)
    from execution.photo_link_outcomes_successor_20261206 import reviewed_photo_paths
    return (result | reviewed_precollect_paths(paths, source=source)
            | reviewed_training_fix_scope(paths, source=source)
            | reviewed_photo_paths(paths, source=source))
