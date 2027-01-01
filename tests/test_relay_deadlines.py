"""Exercise the Docker Desktop relay command deadlines without starting Docker."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


class RelayDeadlines(TestCase):
    @classmethod
    def setUpClass(cls):
        tools = Path(__file__).resolve().parents[1] / "tools" / "elt_bench"
        cls.enterClassContext(patch.object(sys, "path", [str(tools), *sys.path]))
        import attempt

        cls.attempt = attempt

    def test_cold_start_keeps_loopback_and_fast_port_lookup(self):
        with patch.object(self.attempt.subprocess, "run") as run, patch.object(
            self.attempt.subprocess, "check_output", return_value="127.0.0.1:31234\n"
        ) as lookup:
            port = self.attempt.start_desktop_relay(
                "relay", "swe", 8000, "host", {"ELT_EVAL_SWE_IMAGE": "test-image"}
            )
        self.assertEqual(port, 31234)
        self.assertEqual(run.call_args.kwargs["timeout"], 180)
        self.assertEqual(lookup.call_args.kwargs["timeout"], 20)
        self.assertTrue(run.call_args.kwargs["check"])

    def test_network_attach_keeps_egress_alias(self):
        with patch.object(self.attempt.subprocess, "run") as run:
            self.attempt.connect_egress("worker", "private")
        run.assert_called_once_with(
            ["docker", "network", "connect", "--alias", "elt-egress", "private", "worker"],
            check=True, capture_output=True, timeout=120,
        )
