"""Offline controls for the Snowflake worker and the helper mounted in its workspace."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import yaml

from tools.elt_bench import swe_worker, sync_jobs
from tools.elt_bench.common import scoped_task_notes


def resource(n, **kwargs):
    return {
        "type": "airbyte_connection",
        "mode": "managed",
        "instances": [{"attributes": {"connection_id": str(UUID(int=n))}}],
        **kwargs,
    }


class ScopedWorkerTests(unittest.TestCase):
    def test_offline_helpers_import_without_snowflake_extras(self):
        # Use a fresh process so a cached connector cannot mask an eager import.
        tools = Path(__file__).resolve().parents[1] / "tools" / "elt_bench"
        subprocess.run(
            [sys.executable, "-B", "-c", """
import sys
sys.modules.update({"cryptography": None, "snowflake": None})
from attempt import GatewayBridge, install_attempt_inputs, prepare_airbyte
"""],
            cwd=tools,
            timeout=60,
            check=True,
        )

    def test_scoped_installer_keeps_business_rules_before_the_runner_copies_files(self):
        from elt_taskgen.export.eltbench import runtime_documentation_for

        index = runtime_documentation_for({}, "snowflake")["README.md"].rstrip()
        rule = "Report the limit (100 real rows) for each approved customer."
        source = (
            f"{index}\n\n# Customers\n\n## Transformation specification\n\n{rule}\n\n"
            "Create every mart in the same database and schema the raw source\n"
            "tables are loaded into: the destination namespace named in\n"
            "`config.yaml`. A mart built in any other schema is not found and does\n"
            "not count, so do not route marts to a separate schema.\n\n"
            "## Source tables\n\nSource table orders of the sales database (45 real rows).\n"
        )
        result = scoped_task_notes(source)
        self.assertIn(rule, result)
        self.assertIn("Source table orders of the sales database.\n", result)
        self.assertIn("destination namespace assigned in `config.yaml`", result)
        self.assertNotRegex(result, "45 real rows|RUNTIME_STATUS|does not count")
        for change in (source.replace(index, "New note"), source.replace("Create every", "Each")):
            with self.assertRaises(ValueError):
                scoped_task_notes(change)

    def test_only_the_installed_sync_workflow_reaches_the_prompt(self):
        templates = {
            "system_template": "unrelated system message",
            "instance_template": "unrelated check_job_status.py\n\n(Open file: {{open_file}})\n"
            "(Current directory: {{working_dir}})\nbash-$",
        }
        swe_worker.configure_scoped_templates(templates)
        text = templates["system_template"] + templates["instance_template"]
        self.assertNotRegex(
            text, r"(?i)unrelated|check_job_status|grader|oracle|reward|answer.key|score|hidden"
        )
        self.assertIn("sync_jobs.py trigger", text)
        self.assertIn("sync_jobs.py status", text)
        self.assertIn("profiles.yml", text)
        self.assertIn("{{working_dir}}", text)
        self.assertIn("from the loaded data", text)
        self.assertEqual(text.count("submit tool"), 1)
        with self.assertRaises(ValueError):
            swe_worker.configure_scoped_templates({"instance_template": "missing footer"})

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.state = root / "terraform.tfstate"
        self.config = root / "config.yaml"
        ab = {
            "username": "user",
            "password": "private-fixture",
            "server_url": "http://fixture/api/",
        }
        self.config.write_text(yaml.safe_dump({"Airbyte": {"config": ab}}))
        old = resource(3)
        old["instances"][0]["deposed"] = "discarded"
        self.state.write_text(
            json.dumps(
                {
                    "resources": [
                        resource(2),
                        old,
                        resource(1),
                        resource(1),
                        resource(4, mode="data"),
                    ]
                }
            )
        )
        self.args = ["--state", str(self.state), "--config", str(self.config)]
        self.ids = [str(UUID(int=i)) for i in (1, 2)]

    def invoke(self, command, results, *extra):
        def respond(request, **kwargs):
            url = urlsplit(request.full_url)
            self.assertEqual(url.path, "/api/jobs")
            if request.method == "GET":
                query = parse_qs(url.query)
                connection = query["connectionId"][0]
                self.assertEqual(
                    query,
                    {
                        "connectionId": [connection],
                        "limit": ["1"],
                        "orderBy": ["createdAt|DESC"],
                        "jobType": ["sync"],
                    },
                )
                state = results[self.ids.index(connection)]
                job = {"connectionId": connection, "status": state, "jobId": 57}
                if isinstance(state, dict):
                    job.update(state)
                value = {"data": [job] if state is not None else []}
            else:
                self.assertEqual(request.method, "POST")
                self.posts.append(json.loads(request.data))
                value = {"job": {"jobId": 71}}
            return BytesIO(json.dumps(value).encode())

        self.posts = []
        out = StringIO()
        with (
            patch.object(sync_jobs.OPENER, "open", side_effect=respond) as transport,
            redirect_stdout(out),
        ):
            code = sync_jobs.main([command, *self.args, *extra])
        self.assertEqual(transport.call_count, 2 + len(self.posts))
        self.assertNotIn("private-fixture", out.getvalue())
        return code

    def test_status_checks_one_latest_job_per_active_connection(self):
        for state, code in (
            ("succeeded", 0),
            ("failed", 1),
            ("cancelled", 1),
            ("incomplete", 2),
            ("running", 2),
            ("pending", 2),
            ("retrying", 2),
            (None, 2),
        ):
            with self.subTest(state=state):
                self.assertEqual(self.invoke("status", ["succeeded", state]), code)
                self.assertFalse(self.posts)

    def test_trigger_never_duplicates_a_running_or_incomplete_job(self):
        self.assertEqual(self.invoke("trigger", ["running", "incomplete"], "--retry-failed"), 0)
        self.assertFalse(self.posts)
        self.assertEqual(self.invoke("trigger", ["succeeded", None]), 0)
        self.assertEqual(self.posts, [{"jobType": "sync", "connectionId": self.ids[1]}])
        self.assertEqual(self.invoke("trigger", ["failed", "pending"]), 1)
        self.assertFalse(self.posts)
        self.assertEqual(self.invoke("trigger", ["failed", "pending"], "--retry-failed"), 0)
        self.assertEqual(self.posts, [{"jobType": "sync", "connectionId": self.ids[0]}])

    def test_foreign_jobs_unknown_status_and_invalid_state_fail_closed(self):
        for bad in (
            {"connectionId": self.ids[1], "status": "succeeded"},
            {"jobType": "reset", "status": "succeeded"},
            "private-fixture",
        ):
            with self.assertRaises(SystemExit) as context:
                self.invoke("trigger", [bad, "running"])
            self.assertNotIn("private-fixture", str(context.exception))
            self.assertFalse(self.posts)
        self.state.write_text('{"resources":[]}')
        with patch.object(sync_jobs.OPENER, "open") as request, self.assertRaises(SystemExit):
            sync_jobs.main(["status", *self.args])
        request.assert_not_called()

    def test_credentials_are_never_forwarded_through_a_redirect(self):
        self.assertIsNone(sync_jobs.NoRedirect().redirect_request(None, None, 302, "", {}, ""))
