from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

from execution.tablet_source_recovery_candidate import (
    HEALTH_DIMENSIONS,
    stage_candidate,
)
from tablet_autonomous_evolution_v382 import operational_drift, neural_calibration, _digest
from tablet_autonomous_evolution_v387 import autonomous_gate


class SourceRecoveryCandidateTests(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 5, 14, tzinfo=timezone.utc)
        self.baseline = {
            "last_market_regime": "HEALTHY",
            "last_kpis": {"dimensions": dict.fromkeys(HEALTH_DIMENSIONS, 1.0)},
            "quarantines": {},
        }
        self.baseline["last_kpis"]["dimensions"].update(
            source_health=.157895, neural_consensus=.26, resource_headroom=.6)
        self.baseline["last_calibration_error"] = .1
        kpis = self.baseline["last_kpis"]
        kpis["digest_sha256"] = _digest(kpis["dimensions"])
        self.first = self.preview(.763158)
        self.second = self.preview(.78)

    def preview(self, source):
        dims = dict(self.baseline["last_kpis"]["dimensions"],
                    source_health=source, neural_consensus=.244509)
        report = {
            "v400_status": "PLAN_ONLY",
            "autonomous_decision": {"allow_execution": True, "hard_blockers": []},
            "v382_autonomous_gate": {"allow_execution": False, "reasons": ["HIGH_DRIFT_RECOVERY_ONLY"]},
            "v382_state": {"load_status": "loaded", "corruption_hold": False, "write": {"written": False}},
            "policy_evolution_v381": {"corruption_hold": False},
            "v382_neural_calibration": {"hold_recommended": False},
            "v382_verified_reliability": {"quarantine_recommended": False},
            "v385_resource_scheduler": {"resource_state": "NORMAL"},
            "v382_kpis": {"dimensions": dims, "digest_sha256": _digest(dims)},
            "market_adaptation_v381": {"regime": "HEALTHY"},
        }
        report["policy_evolution_v381"]["candidate_actions"] = [
            {"verified_samples": 8, "reward_mean": 0, "neural_score": .6}]
        calibration = neural_calibration(report)
        report["v382_neural_calibration"] = calibration
        drift = operational_drift(self.baseline, report["v382_kpis"], report, calibration)
        self.baseline["last_model_signature"] = drift["model_signature"]
        report["v382_drift"] = drift
        return report

    def candidate(self, delta=timedelta(hours=1)):
        return stage_candidate(self.baseline, self.first, self.second, first_at=self.at,
                               second_at=self.at + delta)

    def assert_held(self, result=None):
        result = self.candidate() if result is None else result
        self.assertEqual(result["status"], "OBSERVATION_HOLD")
        self.assertFalse(result["allow_execution"])
        self.assertFalse(result["allow_state_write"])

    def test_two_stable_improvements_stage_only_and_preserve_inputs(self):
        snapshots = deepcopy((self.baseline, self.first, self.second))
        self.assertEqual(self.first["v382_drift"]["score"], .605263)
        result = self.candidate()
        self.assertEqual(result["status"], "OBSERVATION_CANDIDATE_REVIEW_ONLY")
        self.assertEqual(result["proposed_source_health"], .763158)
        self.assertFalse(result["allow_execution"])
        self.assertFalse(result["allow_state_write"])
        self.assertEqual((self.baseline, self.first, self.second), snapshots)

    def test_source_decline_is_not_recovery_evidence(self):
        self.baseline["last_kpis"]["dimensions"]["source_health"] = .8
        self.baseline["last_kpis"]["digest_sha256"] = _digest(self.baseline["last_kpis"]["dimensions"])
        self.first = self.preview(.19)
        self.second = self.preview(.2)
        self.assert_held()

    def test_single_stale_reversed_or_unstable_sample_is_held(self):
        for delta in [timedelta(0), timedelta(minutes=-30), timedelta(minutes=29), timedelta(hours=7)]:
            with self.subTest(delta=delta):
                self.assert_held(self.candidate(delta))
        self.second = None
        self.assert_held()
        self.second = self.preview(.9)
        self.assert_held()

    def test_valid_window_boundaries(self):
        for delta in [timedelta(minutes=30), timedelta(hours=6)]:
            self.assertEqual(self.candidate(delta)["status"], "OBSERVATION_CANDIDATE_REVIEW_ONLY")

    def test_any_extra_gate_reason_holds(self):
        self.second["v382_autonomous_gate"]["reasons"].append("NEURAL_CALIBRATION_HOLD")
        self.assert_held()

    def test_resource_corruption_quarantine_and_regression_are_not_overridden(self):
        mutations = [
            ("v385_resource_scheduler", "resource_state", "CRITICAL"),
            ("v382_state", "corruption_hold", True),
            ("v382_state", "write", {"written": True}),
            ("policy_evolution_v381", "corruption_hold", True),
            ("v382_verified_reliability", "quarantine_recommended", True),
            ("v382_neural_calibration", "hold_recommended", True),
            ("autonomous_decision", "hard_blockers", ["EVIDENCE_HOLD"]),
            ("v382_drift", "model_signature", "new"),
            ("v382_drift", "market_regime", "FRESHNESS_HOLD"),
        ]
        for section, key, value in mutations:
            with self.subTest(key=key, value=value):
                self.second = deepcopy(self.first)
                self.second[section][key] = value
                self.assert_held()
        self.second = self.preview(.78)
        self.baseline["quarantines"] = {"TRAIN_JOB_STRATEGY": {}}
        self.assert_held()

    def test_unknown_boolean_nonfinite_and_regressed_dimensions_are_held(self):
        for value in [None, True, float("nan"), float("inf"), .59]:
            with self.subTest(value=value):
                self.second["v382_kpis"]["dimensions"]["resource_headroom"] = value
                self.assert_held()

    def test_candidate_is_not_a_v387_training_clearance(self):
        self.assertEqual(self.candidate()["status"], "OBSERVATION_CANDIDATE_REVIEW_ONLY")
        gate = autonomous_gate(
            {"v386_autonomous_gate": {"allow_execution": True}},
            {"selected_action": "TRAIN_JOB_STRATEGY", "selected_confidence": .300463,
             "selected_uncertainty": .699537, "revalidation_required": True,
             "regime_transition": {"level": "STABLE"}},
        )
        self.assertFalse(gate["allow_execution"])
        self.assertIn("LOW_VERIFIED_CONFIDENCE", gate["reasons"])

    def test_replayed_object_and_mismatched_baseline_do_not_stage(self):
        self.second = self.first
        self.assert_held()
        self.second = self.preview(.78)
        self.baseline["last_kpis"]["dimensions"]["market_coverage"] = .7
        self.baseline["last_kpis"]["digest_sha256"] = _digest(self.baseline["last_kpis"]["dimensions"])
        self.assert_held()

    def test_recomputed_drift_excludes_mixed_observations(self):
        for key in ("resource_headroom", "market_freshness", "neural_consensus"):
            with self.subTest(key=key):
                self.second = self.preview(.78)
                self.second["v382_drift"]["components"][key] = .2
                self.assert_held()

    def test_local_recheck_reads_state_twice_and_never_runs_training(self):
        from unittest.mock import patch
        from execution import tablet_source_recovery_candidate as candidate
        state = {"status": "loaded", "corruption_hold": False, "state": self.baseline}
        with patch.object(candidate, "load_state", return_value=state) as read, patch(
                "tablet_autonomous_evolution_v400.run_cycle", return_value=self.first) as run:
            result = candidate.recheck()
            self.assertEqual(read.call_count, 2)
            run.assert_called_once_with(execute=False, apply_capabilities=False, train_meta=False,
                                        apply_skills=False, persist_outputs=False)
            self.assertEqual(result["signed_source_change"], .605263)
            self.assertFalse(result["allow_execution"])
            self.assertFalse(result["allow_state_write"])
            read.side_effect = [state, dict(state, status="corrupt")]
            self.assertNotIn("signed_source_change", candidate.recheck())
            read.side_effect = [state, dict(state, state=dict(self.baseline, history=[{}]))]
            self.assertNotIn("signed_source_change", candidate.recheck())

    def test_no_samples_is_not_measured_zero_drift(self):
        self.second["v382_neural_calibration"] = neural_calibration({})
        self.assertEqual(self.second["v382_drift"]["neural_calibration_delta"], 0)
        self.assert_held()

    def test_stale_kpi_digest_blocks_each_input(self):
        for target in [self.baseline["last_kpis"], self.first["v382_kpis"], self.second["v382_kpis"]]:
            with self.subTest(target=target):
                original = target.copy()
                target["digest_sha256"] = "0" * 64
                self.assert_held()
                target.clear()
                target.update(original)

    def test_reported_zero_must_match_observed_calibration(self):
        self.second["v382_neural_calibration"]["mean_absolute_error"] = .31
        self.assert_held()

    def test_absent_previous_error_or_insufficient_verified_rows_hold(self):
        self.baseline["last_calibration_error"] = None
        self.assert_held()
        self.baseline["last_calibration_error"] = .1
        self.second["policy_evolution_v381"]["candidate_actions"][0]["verified_samples"] = 0
        self.assert_held()
