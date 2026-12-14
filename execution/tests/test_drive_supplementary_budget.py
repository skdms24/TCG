import unittest
from unittest.mock import patch
import supplementary_discovery as discovery
import static_data_publish_gate as gate


class DriveBudget(unittest.TestCase):
    def test_serial_timeouts_leave_room_for_social(self):
        for budget in (90, 180, 300):
            with self.subTest(budget=budget), patch.object(discovery, "TIMEOUT", 30), \
                    patch.dict("os.environ", {"TCG_AUX_ATTEMPT_SECONDS": str(budget)}), \
                    patch.object(discovery, "safe_urlopen", side_effect=TimeoutError()) as send:
                discovery.namu_discovery()
                self.assertEqual(send.call_count, 2 * len(discovery.NAMU_TOPICS))
                self.assertLessEqual(sum(c.kwargs["timeout"] for c in send.call_args_list), budget // 3)

    def test_standalone_and_lower_limit(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(discovery._request_timeout(), discovery.TIMEOUT)
            with patch.dict("os.environ", {"TCG_AUX_ATTEMPT_SECONDS":"300"}), patch.object(discovery,"TIMEOUT",5):
                self.assertEqual(discovery._request_timeout(),5)

    def test_safe_failure_details(self):
        for row in [None, {"error":"secret"}, {"degraded":True}, {"deferred_timeout_pending": True}]:
            info = gate._integration_failure(row)
            self.assertEqual(info["severity"],"critical")
            self.assertEqual(info["code"],"AUXILIARY_INTEGRATION_NOT_CLEAN")
            self.assertNotIn("secret",str(info))
        self.assertEqual(gate._integration_failure(row)["reason"],"TIMEOUT_DEFERRED")
