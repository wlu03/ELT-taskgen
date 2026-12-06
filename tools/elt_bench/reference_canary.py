"""Author and execute the frozen reference through the same live attempt."""
from pathlib import Path
import re

import yaml

from common import SanitizedCommandRunner, read, write
from grade import sync_results
from elt_taskgen.destinations import Destination
from elt_taskgen.generation.plan_validation import mart_inputs
from elt_taskgen.models import TaskIR
from elt_taskgen.runtime.airbyte import AirbyteClient
from elt_taskgen.runtime.process_compliance import terraform_state_connections
from elt_taskgen.training.canonical import (
    render_canonical_main_tf, render_canonical_model, render_dbt_project_yml,
    render_sources_yml, write_canonical_files,
)
from elt_taskgen.training.dbt_runner import DBT_PROFILE_NAME
from swe_worker import swe_docker_args


def run_reference(inputs, work, answer, record, config, credential, network, env, *, host_gateway=None):
    task = TaskIR.model_validate_json((Path(record["frozen_populations"]).parent / "task_ir.json").read_bytes())
    if len({assignment.backend for assignment in task.backends}) != 5:
        raise ValueError("The reference canary must exercise all five source backends")
    contract = read(answer / "runtime" / "airbyte_connector_contract.json")
    airbyte = config["Airbyte"]["config"]
    contract["terraform_provider"]["configuration"]["server_url"] = airbyte["server_url"]
    for source in contract["sources"]:
        if source["key"].startswith("file_"):
            source["definition_id"] = airbyte["files_definition_id"]
    terraform = render_canonical_main_tf(contract)
    terraform = terraform.replace("airbyte_client_id", "airbyte_username").replace("airbyte_client_secret", "airbyte_password")
    terraform = terraform.replace("client_id = ", "username = ").replace("client_secret = ", "password = ")
    terraform = terraform.replace("username_and_password = {\n        password = var.destination_password",
                                  "key_pair_authentication = {\n        private_key = var.destination_key")
    terraform = terraform.replace('variable "destination_password"', 'variable "destination_key"')
    terraform = terraform.replace('  namespace_definition = "destination"\n',
                                  '  namespace_definition = "destination"\n  schedule = { schedule_type = "manual" }\n')
    if "var.destination_key" not in terraform or "var.destination_password" in terraform:
        raise RuntimeError("Canonical Terraform no longer matches the Snowflake key-pair adapter")
    columns = {table.name: {col.name: col.type for col in table.columns} for table in task.tables}
    profiles = {DBT_PROFILE_NAME: {"target": "dev", "outputs": {"dev": {
        **credential, "type": "snowflake", "database": record["database"],
        "schema": config["snowflake"]["config"]["schema"], "threads": 4,
        "private_key_path": "/workspace/snowflake_key.p8",
    }}}}
    write_canonical_files(work / "elt", {
        "main.tf": terraform,
        "dbt_project.yml": render_dbt_project_yml("environment_qualification"),
        "profiles.yml": yaml.safe_dump(profiles),
        "models/sources.yml": render_sources_yml(list(columns), destination=Destination.SNOWFLAKE,
                                                destination_configuration=contract["destination"]["configuration"]),
        **{f"models/{mart.name}.sql": render_canonical_model(
            task.reference.sql_by_mart[mart.name], frozenset(columns), Destination.SNOWFLAKE,
            column_types=columns, upstream_names=mart_inputs(task, mart.plan),
        ) for mart in task.marts},
    })
    pem = (inputs / "snowflake_key.p8").read_text()
    values = {
        "workspace_id": airbyte["workspace_id"], "airbyte_username": airbyte["username"],
        "airbyte_password": airbyte["password"], "custom_api_definition_id": airbyte.get("custom_api_definition_id", ""),
        "postgres_password": config.get("postgres", {}).get("config", {}).get("password", ""),
        "s3_access_key_id": config.get("aws_s3", {}).get("AWS_ACCESS_KEY_ID", ""),
        "s3_secret_access_key": config.get("aws_s3", {}).get("AWS_SECRET_ACCESS_KEY", ""),
        "destination_host": config["snowflake"]["config"]["host"], "destination_username": credential["user"],
        "destination_role": credential["role"], "destination_warehouse": credential["warehouse"], "destination_key": pem,
    }
    variables = work / "elt" / "terraform.auto.tfvars.json"
    write(variables, {name: values[name] for name in re.findall(r'^variable "([^"]+)"', terraform, re.M)})
    runner = SanitizedCommandRunner([airbyte["password"], *pem.splitlines()[1:-1]])
    docker = ["docker", "run", "--rm", *swe_docker_args(network, work), "--workdir", "/workspace/elt"]
    for argv in (("init", "-input=false"), ("apply", "-input=false", "-auto-approve", "-parallelism=1")):
        runner.run([*docker, "--entrypoint", "terraform", env["TERRAFORM_RUNNER_IMAGE"], *argv])
    variables.unlink()
    connections = terraform_state_connections(work / "elt" / "terraform.tfstate")
    if not connections:
        raise RuntimeError("Reference Terraform produced no connections")
    gateway = AirbyteClient(host_gateway or airbyte["server_url"], airbyte["username"], airbyte["password"], timeout=30)
    for _, _, status in sync_results(gateway, sorted(connections), workers=4):
        if status != "succeeded":
            raise RuntimeError("A reference development sync failed")
    runner.run([*docker, "--entrypoint", "dbt", env["DBT_SNOWFLAKE_RUNNER_IMAGE"],
                "run", "--project-dir", ".", "--profiles-dir", "."])
