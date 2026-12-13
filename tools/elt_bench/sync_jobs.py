"""Trigger and inspect Airbyte syncs using the task's installed config."""

from argparse import ArgumentParser
import base64
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

import yaml

FAILED = {"failed", "cancelled", "canceled"}
PENDING = {"pending", "running", "incomplete", "queued", "waiting", "retrying", "unstarted"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(ProxyHandler({}), NoRedirect)


def connection_ids(state):
    ids = set()
    for resource in state["resources"]:
        if resource["type"] != "airbyte_connection" or resource.get("mode", "managed") != "managed":
            continue
        for instance in resource["instances"]:
            if not instance.get("deposed"):
                ids.add(str(UUID(instance["attributes"]["connection_id"])))
    if not ids:
        raise ValueError("No applied connections")
    return sorted(ids)


def request(config, method, path, payload=None):
    pair = f"{config['username']}:{config['password']}".encode()
    req = Request(
        config["server_url"].rstrip("/") + "/" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "Authorization": "Basic " + base64.b64encode(pair).decode(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method=method,
    )
    try:
        with OPENER.open(req, timeout=15) as response:
            payload = response.read(1_048_577)
            if len(payload) > 1_048_576:
                raise ValueError("Unexpected job response")
            return json.loads(payload)
    except HTTPError as error:
        raise SystemExit(f"Airbyte {method} jobs returned HTTP {error.code}") from None
    except OSError:
        raise SystemExit(f"Airbyte {method} jobs could not be reached") from None


def latest_job(config, connection):
    # The scoped gateway fetches each requested job separately from Airbyte.
    # A global limit can miss an older connection after many retries elsewhere.
    query = urlencode(
        {"connectionId": connection, "limit": 1, "orderBy": "createdAt|DESC", "jobType": "sync"}
    )
    rows = request(config, "GET", "jobs?" + query)["data"]
    if not isinstance(rows, list) or len(rows) > 1:
        raise ValueError("Invalid Airbyte job list")
    if not rows:
        return None
    job = rows[0]
    if job["connectionId"] != connection or job.get("jobType", "sync") != "sync":
        raise ValueError("Unexpected Airbyte job")
    return job


def run(args):
    config = yaml.safe_load(args.config.read_bytes())["Airbyte"]["config"]
    endpoint = urlsplit(config["server_url"])
    if (
        endpoint.scheme not in {"http", "https"}
        or not endpoint.hostname
        or endpoint.username is not None
        or endpoint.fragment
        or endpoint.query
    ):
        raise ValueError("Invalid Airbyte endpoint")
    wanted = connection_ids(json.loads(args.state.read_bytes()))
    failed = pending = False
    for connection in wanted:
        prior = latest_job(config, connection)
        status = prior["status"].lower() if prior is not None else "not_started"
        if prior is not None and status not in FAILED | PENDING | {"succeeded"}:
            raise ValueError("Unknown Airbyte job status")
        if args.command == "trigger" and (prior is None or args.retry_failed and status in FAILED):
            job = request(config, "POST", "jobs", {"jobType": "sync", "connectionId": connection})
            job = job.get("data", job.get("job", job))
            print(f"{connection} job {int(job['jobId'])} triggered")
        else:
            failed |= status in FAILED
            pending |= status != "succeeded"
            job_id = int(prior["jobId"]) if prior else "-"
            print(f"{connection} job {job_id} {status}")
    if failed:
        return 1
    return 2 if args.command == "status" and pending else 0


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("trigger", "status"))
    parser.add_argument("--state", type=Path, default=Path("/workspace/elt/terraform.tfstate"))
    parser.add_argument("--config", type=Path, default=Path("/workspace/config.yaml"))
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args(argv)
    if args.retry_failed and args.command != "trigger":
        parser.error("--retry-failed requires trigger")
    try:
        return run(args)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, yaml.YAMLError):
        raise SystemExit(
            "Check config.yaml, applied Terraform state and Airbyte job responses"
        ) from None


if __name__ == "__main__":
    raise SystemExit(main())
