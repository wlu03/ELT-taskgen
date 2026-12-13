"""Fail-closed launch checks for the live evaluation harness."""
import json
from hashlib import sha256
from ipaddress import ip_address
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from common import REPO, environment_variables, read
from elt_taskgen.export.eltbench import assert_public_runtime_shape, assert_public_runtime_tree_clean
from elt_taskgen.generation.source_data import _population_data_hashes
from elt_taskgen.models import PopulationName, TaskIR
from elt_taskgen.reference.gold import load_gold
from elt_taskgen.runtime.attestation import isolation_preflight


class EvaluationSecurityError(RuntimeError):
    pass


EGRESS_PROXY = "http://elt-egress:3128"
LOOPBACK_BRIDGE = {"com.docker.network.bridge.host_binding_ipv4": "127.0.0.1"}
PINNED_IMAGE = re.compile(r".+@sha256:[a-f0-9]{64}")


def load_desktop_config(root):
    path = root / "desktop_config.json"
    if path.is_file():
        selected = read(path)
        names = {"ELT_EVAL_SWE_IMAGE", "ELT_EVAL_FILE_CONNECTOR_DIGEST"}
        if set(selected) != names or any(not isinstance(value, str) for value in selected.values()):
            raise EvaluationSecurityError("Docker Desktop evaluation image configuration is invalid")
        os.environ.update(selected)


def qualification_digest(root):
    readiness = root / "readiness.json"
    digest = sha256(readiness.read_bytes())
    for module in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(module.name.encode())
        digest.update(sha256(module.read_bytes()).digest())
    bench = Path(os.environ.get("ELT_BENCH_DIR", REPO.parent / "ELT-Bench")) / "agents" / "SWE-agent"
    for module in [
        bench / "run_elt.py", bench / "config" / "elt_fc.yaml",
        *sorted((bench.parent / "common").glob("*.py")),
        *sorted((bench / "sweagent").rglob("*.py")),
    ]:
        digest.update(sha256(module.read_bytes()).digest())
    for record in read(readiness)["records"].values():
        root_path = Path(record["public"])
        for path in sorted(root_path.rglob("*")):
            if path.is_file():
                digest.update(str(path.relative_to(root_path)).encode())
                digest.update(sha256(path.read_bytes()).digest())
        populations = Path(record["frozen_populations"])
        for population in PopulationName:
            digest.update(sha256((populations / population.value / "materialization_manifest.json").read_bytes()).digest())
    env = environment_variables()
    for name in ("ELT_EVAL_SWE_IMAGE", "ELT_EVAL_SNOWFLAKE_HOST", "ELT_EVAL_SNOWFLAKE_NETWORK_POLICY",
                 "ELT_EVAL_EGRESS_PROXY_CONTAINER", "ELT_EVAL_FILE_CONNECTOR_DIGEST",
                 "TERRAFORM_RUNNER_IMAGE", "DBT_SNOWFLAKE_RUNNER_IMAGE"):
        digest.update(name.encode())
        digest.update(sha256(env.get(name, "").encode()).digest())
    return digest.hexdigest()


def reference_canary_output(root):
    return root / "environment_qualification" / qualification_digest(root)


def require_reference_canary(root, *, desktop=False):
    path = reference_canary_output(root) / "result.json"
    paths = sorted((root / "environment_qualification").glob("*/result.json"),
                   key=lambda candidate: candidate.stat().st_mtime, reverse=True) if desktop else [path]
    for candidate in paths:
        if candidate.is_file() and matching_reference_canary(root, candidate, desktop=desktop):
            return
    if not any(candidate.is_file() for candidate in paths):
        raise EvaluationSecurityError("Run the model-free reference canary for this harness before launching the agent")
    raise EvaluationSecurityError("The model-free reference canary has not qualified this harness")


def matching_reference_canary(root, path, *, desktop):
    report = read(path)
    record = next((r for r in read(root / "readiness.json")["records"].values()
                   if r["task_id"] == report.get("task_id")), {})
    expected_marts = record.get("marts")
    hidden = report.get("hidden", {})
    cleanup = report.get("cleanup", {})
    if (report.get("status") != "completed" or not report.get("reference_canary")
            or report.get("deployment_lane") != ("docker_desktop" if desktop else "attested_linux")
            or report.get("qualification_sha256") != path.parent.name
            or report.get("agent", {}).get("model_calls") != 0
            or not report.get("development_stage1_passed")
            or report.get("development_credential_revoked") is not True
            or not expected_marts or report.get("development_marts_passed") != expected_marts
            or set(hidden) != {"primary", "resampled", "counterfactual", "stress"}
            or any(not p.get("stage1_passed") or p.get("marts_passed") != expected_marts for p in hidden.values())
            or not {"container", "airbyte_workspace", "sources", "snowflake"} <= cleanup.keys()
            or any(v != "removed" for v in cleanup.values())):
        return False
    return True


def safe_agent_network(compose, name):
    compose["networks"]["default"]["internal"] = True
    compose["networks"]["agent"] = {
        "name": name, "internal": True, "driver_opts": LOOPBACK_BRIDGE,
    }
    for name in ("elt-api", "elt-files"):
        compose["services"][name]["networks"] = ["default", "agent"]


def agent_gateway_address(network):
    details = docker_json("network", "inspect", network)[0]
    if not details["Internal"] or (details.get("Options") or {}).get(next(iter(LOOPBACK_BRIDGE))) != "127.0.0.1":
        raise EvaluationSecurityError("Agent network lost its private, loopback-only configuration")
    gateways = [entry.get("Gateway") for entry in details["IPAM"]["Config"]]
    ipv4 = [address for address in gateways if address and ip_address(address).version == 4]
    if len(ipv4) != 1:
        raise EvaluationSecurityError("Agent network requires exactly one IPv4 gateway")
    return ipv4[0]


def verify_inputs(root):
    records = read(root / "readiness.json")["records"].values()
    public_root = (root / "inputs").resolve(strict=True)
    private_root = (root / "private").resolve(strict=True)
    if public_root == private_root or public_root in private_root.parents or private_root in public_root.parents:
        raise EvaluationSecurityError("Public and private task trees overlap")
    workspaces = (root.parent / "workspaces").resolve(strict=True)
    seen = set()
    for record in records:
        public = Path(record["public"]).resolve(strict=True)
        private = Path(record["private"]).resolve(strict=True)
        populations = Path(record["frozen_populations"]).resolve(strict=True)
        if (public.parent != public_root or private.parent != private_root
                or not populations.is_relative_to(workspaces)):
            raise EvaluationSecurityError("Task inputs resolve outside their assigned trees")
        if any(path.is_symlink() for top in (public, private, populations) for path in top.rglob("*")):
            raise EvaluationSecurityError("A task input tree contains a symbolic link")
        task = TaskIR.model_validate_json((populations.parent / "task_ir.json").read_bytes())
        task_hash = task.content_hash()
        if task.task_id != record["task_id"] or task_hash != record["content_sha256"] or task.task_id in seen:
            raise EvaluationSecurityError("Task identity does not match the frozen roster")
        seen.add(task.task_id)
        assert_public_runtime_shape(public)
        assert_public_runtime_tree_clean(task, public)
        gold = load_gold(private / "answer_key")
        if gold.task_id != task.task_id or gold.task_content_hash != task_hash:
            raise EvaluationSecurityError("Answer key does not match the frozen task")
        for population in PopulationName:
            directory = populations / population.value
            manifest = read(directory / "materialization_manifest.json")
            if (manifest.get("task_id") != task.task_id
                    or manifest.get("task_content_hash") != task_hash
                    or manifest.get("population_name") != population.value
                    or manifest.get("population_spec_hash") != task.population(population).content_hash()
                    or manifest.get("files") != _population_data_hashes(directory)):
                raise EvaluationSecurityError("Frozen population identity or file digest changed")
    if len(seen) != 50:
        raise EvaluationSecurityError("The frozen roster does not contain 50 unique tasks")


def docker_json(*arguments):
    try:
        result = subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True, timeout=20)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise EvaluationSecurityError("Docker could not verify the evaluation environment") from error


def require_launch_preflight(root, agent, *, verify_roster=True, desktop=False):
    env = environment_variables()
    observed = isolation_preflight(environ=env)
    if desktop:
        info = docker_json("info", "--format", "{{json .}}")
        if "docker desktop" not in str(info.get("OperatingSystem", "")).lower() or agent != "swe":
            raise EvaluationSecurityError("The local development lane requires Docker Desktop and SWE-agent")
    elif not observed.passed:
        raise EvaluationSecurityError("Sandbox host failed isolation preflight (" + ", ".join(observed.failures) + ")")
    ports = docker_json("inspect", "--format", "{{json .NetworkSettings.Ports}}", "airbyte-abctl-control-plane")
    if not desktop:
        for mappings in ports.values():
            if any(binding["HostIp"] not in {"127.0.0.1", "::1"} for binding in mappings or []):
                raise EvaluationSecurityError("Shared Airbyte publishes a port outside loopback")
    if agent != "swe":
        raise EvaluationSecurityError("This live isolation configuration requires the SWE worker")
    image = env.get("ELT_EVAL_SWE_IMAGE", "")
    if not PINNED_IMAGE.fullmatch(image):
        raise EvaluationSecurityError("Set ELT_EVAL_SWE_IMAGE to an immutable registry digest")
    docker_json("image", "inspect", image)
    endpoint = urlsplit(env.get("AIRBYTE_HARNESS_URL", ""))
    if endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise EvaluationSecurityError("The Airbyte admin endpoint must be local to the harness host")
    verify_file_connector(env)
    if not desktop:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env.get("ELT_EVAL_SNOWFLAKE_NETWORK_POLICY", "")):
            raise EvaluationSecurityError("Configure a Snowflake network policy for evaluation users")
        require_live_isolation(env)
    if verify_roster:
        verify_inputs(root)


def verify_file_connector(env):
    expected = env.get("ELT_EVAL_FILE_CONNECTOR_DIGEST", "")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", expected):
        raise EvaluationSecurityError("Configure the reviewed Airbyte File connector digest")
    command = ["docker", "exec", "airbyte-abctl-control-plane", "ctr", "--namespace", "k8s.io", "images", "ls"]
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as error:
        raise EvaluationSecurityError("Airbyte node could not verify the File connector image") from error
    matching = [line.split()[2] for line in result.stdout.splitlines()
                if line.startswith("ghcr.io/wlu03/elt-taskgen-source-file:0.6.0-ca-temporal1 ")]
    if matching != [expected]:
        raise EvaluationSecurityError("Airbyte File connector image differs from the reviewed digest")


def require_live_isolation(env, network="elt-cloud-egress", *, proxy_container=None):
    gateway = agent_gateway_address(network)
    proxy = proxy_container or env.get("ELT_EVAL_EGRESS_PROXY_CONTAINER", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", proxy):
        raise EvaluationSecurityError("Configure a dedicated benchmark Snowflake egress proxy")
    inspected = docker_json("inspect", proxy)[0]
    attached = inspected["NetworkSettings"]["Networks"].get(network, {})
    if not inspected["State"]["Running"] or "elt-egress" not in (attached.get("Aliases") or []):
        raise EvaluationSecurityError("Snowflake egress proxy is unavailable on the private grading network")
    image = env.get("DBT_SNOWFLAKE_RUNNER_IMAGE", "")
    host = env.get("ELT_EVAL_SNOWFLAKE_HOST", "")
    if not PINNED_IMAGE.fullmatch(image) or not re.fullmatch(r"[a-z0-9.-]+\.snowflakecomputing\.com", host):
        raise EvaluationSecurityError("Configure a pinned dbt image and the exact benchmark Snowflake hostname")
    probe = """
import socket
import sys
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

proxy, snowflake, gateway = sys.argv[1:]
direct = build_opener(ProxyHandler({}))
scoped = build_opener(ProxyHandler({"http": proxy, "https": proxy}))
try:
    with scoped.open(Request("https://" + snowflake, method="HEAD"), timeout=8):
        pass
except HTTPError as error:
    if error.code not in (400, 401, 403, 404, 405):
        raise SystemExit(1)
try:
    socket.getaddrinfo("example.com", 443)
except socket.gaierror:
    pass
else:
    raise SystemExit(1)
for opener in (direct, scoped):
    try:
        with opener.open(Request("https://example.com", method="HEAD"), timeout=5):
            raise SystemExit(1)
    except HTTPError as error:
        if opener is direct or error.code not in (403, 451):
            raise SystemExit(1)
    except URLError:
        pass
for host in (gateway, "host.docker.internal"):
    for port in (8000, 8006):
        try:
            connection = socket.create_connection((host, port), timeout=2)
        except OSError:
            continue
        connection.close()
        raise SystemExit(1)
"""
    try:
        subprocess.run([
            "docker", "run", "--rm", "--pull=never", "--network", network,
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only",
            "--entrypoint", "python", image, "-c", probe, EGRESS_PROXY, host, gateway,
        ], check=True, capture_output=True, timeout=35)
    except (OSError, subprocess.SubprocessError) as error:
        raise EvaluationSecurityError("Private network failed the Snowflake/host/public egress probe") from error
