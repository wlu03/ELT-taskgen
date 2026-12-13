"""Run ELT-Bench SWE-agent with scoped development inputs and Claude Opus 4.7."""
import base64
from contextlib import contextmanager, suppress
import importlib.util
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import subprocess
import sys
import time
from urllib.request import ProxyHandler, Request, build_opener

import yaml


SCOPED_TASK = """Build and run an Airbyte to Snowflake pipeline with Terraform and dbt.
Read /workspace/documentation/README.md, data_model.yaml and schemas/ for
the task. Preserve the supplied inputs and elt/main.tf. Use the assigned
sources, workspace, connector IDs and namespace in /workspace/config.yaml.
Keep credentials out of messages and source files. Tool output masks secrets.

Work in /workspace/elt. Configure the Airbyte provider and resources in
Terraform. See documentation/airbyte_Provider.md, destination_snowflake.md
and connection.md under /workspace. Read credentials from the installed
config and use the assigned Snowflake key file. Include all configured
streams with their names and sync modes. Initialize, validate, plan and
apply Terraform. Keep the resources and elt/terraform.tfstate in place.

Run python /workspace/sync_jobs.py trigger and check the returned jobs
with python /workspace/sync_jobs.py status. See documentation/trigger_job.md.
Confirm that every sync succeeded before running dbt.

Derive the requested tables from the loaded data. Keep one dbt project
and its profiles.yml under /workspace/elt. Run dbt from that project,
verify the tables in the assigned namespace and leave your files in place.
Finish with the submit tool after verifying the pipeline."""


def configure_scoped_templates(templates):
    """Keep the native SWE tool protocol and use only the installed sync workflow."""
    _, marker, footer = templates["instance_template"].partition("(Open file:")
    if not marker or "{{working_dir}}" not in footer:
        raise ValueError("Unexpected SWE workspace template")
    templates["system_template"] = (
        "Your shell starts in /workspace. Use one tool call per response and wait for its result."
    )
    templates["instance_template"] = SCOPED_TASK + "\n\n" + marker + footer


def swe_docker_args(network, workspace):
    uid, gid = os.getuid(), os.getgid()
    if not uid:
        raise ValueError("Run the SWE worker as an unprivileged host user")
    return [
        "--network", network, "--user", f"{uid}:{gid}",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256",
        "--memory", "4g", "--cpus", "2", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,size=512m", "--env", "HOME=/tmp",
        "--env", "HTTPS_PROXY=http://elt-egress:3128",
        "--mount", f"type=bind,src={workspace},dst=/workspace",
    ]


@contextmanager
def private_swe_runtime(spec, workspace):
    """Control SWE-ReX over its private container address from the Linux host."""
    container = spec["container"]
    network = spec["network"]
    token = token_urlsafe(32)
    try:
        try:
            subprocess.run([
                "docker", "run", "--rm", "--detach", "--pull=never", "--name", container,
                *swe_docker_args(network, workspace), "--tmpfs",
                f"/root:rw,exec,nosuid,size=64m,mode=0700,uid={os.getuid()},gid={os.getgid()}",
                "--entrypoint", "swerex-remote",
                spec["agent_image"], "--auth-token", token,
            ], check=True, capture_output=True, timeout=45)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("Docker could not start the private SWE-ReX container") from None
        networks = subprocess.check_output([
            "docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", container,
        ], text=True, timeout=20)
        address = IPv4Address(json.loads(networks)[network]["IPAddress"])
        if not address.is_private or address.is_loopback or address.is_link_local:
            raise RuntimeError("SWE-ReX did not receive a private network address")
        url = "http://127.0.0.1" if spec.get("control_port") else f"http://{address}"
        port = int(spec.get("control_port", 8000))
        opener = build_opener(ProxyHandler({}))
        until = time.monotonic() + 45
        while True:
            try:
                with opener.open(Request(f"{url}:{port}/is_alive", headers={"X-API-Key": token}), timeout=2) as reply:
                    if reply.status == 200:
                        break
            except OSError:
                if time.monotonic() >= until:
                    raise RuntimeError("The Linux host could not reach the private SWE-ReX control endpoint") from None
                time.sleep(0.5)
        yield {"type": "remote", "host": url, "port": port, "auth_token": token, "timeout": 30}
    finally:
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=30)


def load_runner(path):
    spec = importlib.util.spec_from_file_location("upstream_elt_swe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_redactor(inputs, *extra):
    cfg = yaml.safe_load((inputs / "config.yaml").read_text())["Airbyte"]["config"]
    pair = f"{cfg['username']}:{cfg['password']}"
    pem_lines = (inputs / "snowflake_key.p8").read_text().splitlines()[1:-1]
    sensitive = [
        cfg["password"], base64.b64encode(pair.encode()).decode(),
        *pem_lines, *extra,
    ]

    def sanitize(value):
        if isinstance(value, str):
            for secret in sensitive:
                if secret:
                    value = value.replace(secret, "[scoped credential]")
            return value
        if isinstance(value, list):
            return [sanitize(child) for child in value]
        if isinstance(value, dict):
            return {key: sanitize(child) for key, child in value.items()}
        return value

    return sanitize


def write_status(path, status, calls=0, cost=0.0):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"status": status, "model_calls": calls, "model_cost_usd": cost}) + "\n")
    tmp.chmod(0o600)
    tmp.replace(path)


def run(spec):
    upstream_root = Path(spec["upstream"]).resolve()
    sys.path.insert(0, str(upstream_root))
    upstream = load_runner(upstream_root / "run_elt.py")
    import litellm
    from sweagent.run.run_single import RunSingle, RunSingleConfig

    inputs = Path(spec["input_dir"])
    work = Path(spec["workspace"])
    attempt = work.parent
    upstream.copy_task_input(inputs, work)
    config_file = attempt / "swe.yaml"
    upstream.write_destination_config("snowflake", config_file)
    config = yaml.safe_load(config_file.read_text())
    configure_scoped_templates(config["agent"]["templates"])
    smoke = spec.get("smoke", False)
    model = "instant_empty_submit" if smoke else "claude-opus-4-7"
    config["agent"]["model"] = {
        "name": model, "temperature": 1.0, "per_instance_cost_limit": spec["budget_usd"],
    }
    config["env"] = {
        "repo": {"type": "preexisting", "repo_name": "workspace"},
    }
    config["problem_statement"] = {"type": "empty", "id": spec["task_id"]}
    config["output_dir"] = str(attempt / "swe-trajectory")
    empty_env = attempt / "swe-empty.env"
    empty_env.touch()
    config["env_var_path"] = str(empty_env)

    status = Path(spec["status"])
    write_status(status, "starting_environment")
    with private_swe_runtime(spec, work) as deployment:
        config["env"]["deployment"] = deployment
        try:
            run_agent(spec, config, inputs, status, RunSingle, RunSingleConfig, litellm)
        except Exception as error:
            scrub = make_redactor(inputs, deployment["auth_token"])
            raise RuntimeError(scrub(str(error))) from None


def run_agent(spec, config, inputs, status, RunSingle, RunSingleConfig, litellm):
    from swerex.exceptions import DeploymentNotStartedError

    sanitize = make_redactor(inputs, config["env"]["deployment"]["auth_token"])
    real_completion = litellm.completion
    litellm.drop_params = True
    successful_calls = 0

    def completion(*args, **kwargs):
        nonlocal successful_calls
        kwargs["messages"] = sanitize(kwargs["messages"])
        write_status(status, "requesting_model", successful_calls)
        result = real_completion(*args, **kwargs)
        successful_calls += 1
        write_status(status, "agent_running", successful_calls)
        return result

    litellm.completion = completion
    os.chdir(spec["upstream"])
    runner = RunSingle.from_config(RunSingleConfig.model_validate(config))
    try:
        runner.run()
        file = Path(config["output_dir"]) / spec["task_id"] / (spec["task_id"] + ".traj")
        trajectory = json.loads(file.read_text())
        info = trajectory.get("info", {})
        stats = info.get("model_stats", {})
        calls = stats.get("api_calls", 0)
        cost = round(stats.get("instance_cost", 0.0), 6)
        exit_status = str(info.get("exit_status", ""))
        smoke = spec.get("smoke", False)
        if not exit_status or "exit_error" in exit_status or (not smoke and not calls):
            raise RuntimeError(f"SWE-agent finished with {exit_status or 'no status'} and {calls} model calls")
        result = Path(spec["result"])
        result.write_text(json.dumps(sanitize(trajectory), indent=2, default=str) + "\n")
        result.chmod(0o600)
        write_status(status, exit_status, calls if not smoke else 0, cost)
    finally:
        with suppress(DeploymentNotStartedError):
            runner.env.close()


if __name__ == "__main__":
    run(json.loads(Path(sys.argv[1]).read_text()))
