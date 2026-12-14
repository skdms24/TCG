"""Stage a bounded source-health observation candidate; never grant execution.

Call with two independently collected, local V400 previews and the same V382
last-good state. This is a review contract, not a supervisor or state writer.
"""
from datetime import datetime, timedelta
from math import isfinite

from tablet_autonomous_evolution_v382 import DRIFT_HIGH, DRIFT_MEDIUM, load_state, _digest, neural_calibration

MIN_INTERVAL = timedelta(minutes=30)
MAX_INTERVAL = timedelta(hours=6)
MAX_SOURCE_SPREAD = 0.05
PROTECTED_DIMENSIONS = (
    "market_freshness", "market_coverage", "resource_headroom",
    "policy_contract", "safety_boundary", "evidence_commit",
    "state_integrity", "recovery_integrity", "proposal_boundary",
)
HEALTH_DIMENSIONS = ("source_health", "neural_consensus", *PROTECTED_DIMENSIONS)
RECOVERY_RECIPE = "READ_ONLY_SOURCE_OBSERVATION"


def _obj(value):
    return value if isinstance(value, dict) else {}


def _score(value):
    if type(value) not in (int, float) or not 0 <= value <= 1 or not isfinite(value):
        return None
    return value


def _dimensions(kpis):
    data = _obj(_obj(kpis).get("dimensions"))
    try:
        if _obj(kpis).get("digest_sha256") != _digest(data):
            return None
    except (TypeError, ValueError, RecursionError):
        return None
    scores = {name: _score(data.get(name)) for name in HEALTH_DIMENSIONS}
    return scores if all(value is not None for value in scores.values()) else None


def _consistent(dimensions, previous, drift):
    components = _obj(drift.get("components"))
    return all(_score(components.get(key)) == round(abs(dimensions[key] - previous[key]), 6)
               for key in ("source_health", "neural_consensus", "market_coverage",
                           "market_freshness", "resource_headroom"))


def _calibration_status(report, baseline):
    previous = _score(baseline.get("last_calibration_error"))
    observed = _obj(report.get("v382_neural_calibration"))
    try:
        computed = neural_calibration(report)
    except (ValueError, TypeError, OverflowError):
        return "INVALID_CALIBRATION"
    current = _score(computed.get("mean_absolute_error"))
    if current is None or _score(observed.get("mean_absolute_error")) is None:
        return "INSUFFICIENT_VERIFIED_CALIBRATION"
    if previous is None:
        return "MISSING_BASELINE_CALIBRATION"
    if any(observed.get(k) != v for k, v in computed.items()):
        return "INCONSISTENT_CALIBRATION"
    if current != previous:
        return "CALIBRATION_CHANGED"
    return "MEASURED_UNCHANGED"


def _source_sample(report, baseline, baseline_dimensions):
    report = _obj(report)
    upstream = _obj(report.get("autonomous_decision"))
    gate = _obj(report.get("v382_autonomous_gate"))
    state = _obj(report.get("v382_state"))
    policy = _obj(report.get("policy_evolution_v381"))
    drift = _obj(report.get("v382_drift"))
    scheduler = _obj(report.get("v385_resource_scheduler"))
    calibration = _obj(report.get("v382_neural_calibration"))
    reliability = _obj(report.get("v382_verified_reliability"))
    dimensions = _dimensions(report.get("v382_kpis"))
    if (
        report.get("v400_status") != "PLAN_ONLY"
        or upstream.get("allow_execution") is not True
        or upstream.get("hard_blockers") != []
        or gate.get("allow_execution") is not False
        or gate.get("reasons") != ["HIGH_DRIFT_RECOVERY_ONLY"]
        or state.get("load_status") != "loaded"
        or state.get("corruption_hold") is not False
        or _obj(state.get("write")).get("written") is not False
        or policy.get("corruption_hold") is not False
        or calibration.get("hold_recommended") is not False
        or _calibration_status(report, baseline) != "MEASURED_UNCHANGED"
        or reliability.get("quarantine_recommended") is not False
        or scheduler.get("resource_state") != "NORMAL"
        or dimensions is None
        or not _consistent(dimensions, baseline_dimensions, drift)
    ):
        return None
    source = dimensions["source_health"]
    previous = baseline_dimensions["source_health"]
    if (
        drift.get("level") != "HIGH"
        or drift.get("market_regime") != "HEALTHY"
        or baseline.get("last_market_regime") != "HEALTHY"
        or not baseline.get("last_model_signature")
        or baseline["last_model_signature"] != drift.get("model_signature")
        or _score(drift.get("neural_calibration_delta")) != 0
        or round(source - previous, 6) < DRIFT_HIGH
        or _score(drift.get("score")) != round(source - previous, 6)
        or _score(_obj(drift.get("components")).get("source_health")) != drift["score"]
        or abs(dimensions["neural_consensus"] - baseline_dimensions["neural_consensus"]) >= DRIFT_MEDIUM
        or any(dimensions[name] < baseline_dimensions[name] for name in PROTECTED_DIMENSIONS)
        or any(dimensions[name] != 1.0 for name in (
            "policy_contract", "safety_boundary", "evidence_commit", "state_integrity",
            "recovery_integrity", "proposal_boundary",
        ))
    ):
        return None
    return source


def stage_candidate(baseline, first, second, *, first_at, second_at):
    """Return review data, not permission to write or to run any controller.

    Timestamps must come from distinct local observations, not log replay.
    The caller must bind them to its own observation provenance.
    """
    result = {"status": "OBSERVATION_HOLD", "allow_execution": False,
              "allow_state_write": False, "recovery_recipe": None}
    if first is second or not isinstance(first_at, datetime) or not isinstance(second_at, datetime):
        return result
    if first_at.utcoffset() is None or second_at.utcoffset() is None or not (
        MIN_INTERVAL <= second_at - first_at <= MAX_INTERVAL
    ):
        return result
    baseline = _obj(baseline)
    dimensions = _dimensions(baseline.get("last_kpis"))
    if dimensions is None or baseline.get("quarantines") != {}:
        return result
    sources = [_source_sample(report, baseline, dimensions) for report in (first, second)]
    if None in sources or round(abs(sources[0] - sources[1]), 6) > MAX_SOURCE_SPREAD:
        return result
    return {**result, "status": "OBSERVATION_CANDIDATE_REVIEW_ONLY",
            "recovery_recipe": RECOVERY_RECIPE, "proposed_source_health": min(sources),
            "previous_source_health": dimensions["source_health"],
            "observed_at": [first_at.isoformat(), second_at.isoformat()]}


def recheck():
    """Compare one fresh, non-persisting controller preview with local V382 state."""
    from tablet_autonomous_evolution_v400 import run_cycle

    hold = {"status": "BASELINE_UNAVAILABLE", "allow_execution": False,
            "allow_state_write": False}
    before = load_state()
    if before.get("status") != "loaded" or before.get("corruption_hold") is not False:
        return hold
    baseline = before["state"]
    previous = _dimensions(baseline.get("last_kpis"))
    if previous is None:
        return hold
    report = run_cycle(execute=False, apply_capabilities=False, train_meta=False,
                       apply_skills=False, persist_outputs=False)
    if load_state() != before:
        return {**hold, "status": "BASELINE_CHANGED"}
    current = _dimensions(report.get("v382_kpis"))
    state = _obj(report.get("v382_state"))
    if (report.get("v400_status") != "PLAN_ONLY" or current is None
            or state.get("load_status") != "loaded" or state.get("corruption_hold") is not False
            or _obj(state.get("write")).get("written") is not False
            or not _consistent(current, previous, _obj(report.get("v382_drift")))):
        return {**hold, "status": "INCONSISTENT_PREVIEW"}
    eligible = (baseline.get("quarantines") == {}
                and _source_sample(report, baseline, previous) is not None)
    return {**hold, "status": "SINGLE_OBSERVATION_ONLY" if eligible else "OBSERVATION_HOLD",
            "calibration_check": _calibration_status(report, baseline),
            "signed_source_change": round(current["source_health"] - previous["source_health"], 6),
            "source_health": current["source_health"], "baseline_source_health": previous["source_health"],
            "recovery_selected": _obj(report.get("v382_autonomous_gate")).get("recovery_action") is True}


if __name__ == "__main__":
    import json
    print(json.dumps(recheck(), allow_nan=False))
