"""Local configuration and audit helpers for ELT-Bench evaluation."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

from elt_taskgen.runtime.process import CommandResult, ProcessFailure
from elt_taskgen.runtime.snowflake import (
    _attempt_principal_names, _existing_owned, _quote_literal, _show_comment,
    attempt_marker, quote_identifier,
)


REPO = Path(__file__).resolve().parents[2]
PROFILE = os.environ.get("ELT_EVAL_SNOWFLAKE_PROFILE", "kang_lab_keypair")


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")
    path.chmod(0o600)


def scoped_task_notes(text):
    """Adapt a frozen Snowflake specification before the client copies it."""
    from elt_taskgen.export.eltbench import runtime_documentation_for

    index = runtime_documentation_for({}, "snowflake")["README.md"].rstrip()
    if not text.startswith(index + "\n\n# "):
        raise ValueError("Unrecognized public task index")
    specification, section, tables = text[len(index):].partition("## Source tables\n")
    placement = (
        "Create every mart in the same database and schema the raw source\n"
        "tables are loaded into: the destination namespace named in\n"
        "`config.yaml`. A mart built in any other schema is not found and does\n"
        "not count, so do not route marts to a separate schema."
    )
    if not section or specification.count(placement) != 1:
        raise ValueError("Unrecognized public transformation specification")
    # Remove the source catalog's installation-specific cardinalities only.
    tables = re.sub(
        r"^(Source table \w+ of the \w+ database) \(\d+ real rows\)\.$",
        r"\1.", tables, flags=re.MULTILINE,
    )
    instructions = "Create the requested models in the destination namespace assigned in `config.yaml`."
    return (
        "The connector examples are illustrative. Use the assigned settings in "
        "`/workspace/config.yaml`." + specification.replace(placement, instructions) + section + tables
    )


def environment_variables():
    env = {}
    env_path = REPO / ".env"
    if not env_path.is_file():
        return dict(os.environ)
    for line in env_path.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            name, value = line.split("=", 1)
            items = shlex.split(value, comments=True)
            if len(items) == 1:
                env[name.strip()] = items[0]
    return {**env, **os.environ}


class SanitizedCommandRunner:
    def __init__(self, secrets_to_redact):
        self.secrets = secrets_to_redact

    def run(self, argv, *, cwd=None, env=None, stdin_path=None):
        if stdin_path is not None:
            raise ValueError("Evaluation Docker commands require no input stream")
        result = subprocess.run(argv, cwd=cwd, env={**os.environ, **(env or {})},
                                capture_output=True, text=True, timeout=250)
        if result.returncode:
            output = re.sub(r"\x1b\[[0-9;]*m", "", result.stderr + "\n" + result.stdout)
            for value in self.secrets:
                if value:
                    output = output.replace(value, "[redacted]")
            raise ProcessFailure(output.strip()[-5000:])
        return CommandResult(result.returncode, result.stdout, result.stderr)


def cleanup_snowflake(admin, database):
    owner, user, warehouse = _attempt_principal_names(database)
    with admin.cursor() as cur:
        owned = _existing_owned(cur, database)
        grading_user = grading_user_name(database)
        exists, marker = _show_comment(cur, "USERS", grading_user)
        if exists:
            if marker != attempt_marker(database):
                raise RuntimeError("Refusing to remove a grading user owned by another job")
            cur.execute(f"DROP USER {quote_identifier(grading_user)}")
        if _show_comment(cur, "USERS", grading_user)[0]:
            raise RuntimeError("Task grading identity still exists")
        for role, what, name in (("SYSADMIN", "DATABASE", database), ("SYSADMIN", "WAREHOUSE", warehouse),
                                 ("SECURITYADMIN", "USER", user), ("SECURITYADMIN", "ROLE", owner)):
            if owned[what.lower()]:
                cur.execute(f"USE ROLE {role}")
                cur.execute(f"DROP {what} IF EXISTS {quote_identifier(name)}")
        if any(_existing_owned(cur, database).values()):
            raise RuntimeError("Task Snowflake resources still exist")


def grading_user_name(database):
    return database.upper() + "_GRADER"


def qualify_snowflake(admin, database, policy, *, desktop=False):
    with admin.cursor() as cur:
        if any(_existing_owned(cur, database).values()) or _show_comment(cur, "USERS", grading_user_name(database))[0]:
            raise RuntimeError("The attempt namespace already exists")
        if desktop and not policy:
            return
        quote_identifier(policy)
        cur.execute("SHOW GRANTS TO ROLE PUBLIC")
        columns = [column.name.lower() for column in cur.description]
        grants = [dict(zip(columns, row)) for row in cur.fetchall()]
        if any(grant["granted_on"] in {"WAREHOUSE", "COMPUTE_POOL", "ROLE"}
               or (grant["granted_on"] in {"TABLE", "VIEW", "DATABASE", "SCHEMA"}
                   and str(grant["name"]).split(".", 1)[0].strip('"').upper()
                   not in {"SNOWFLAKE", "SNOWFLAKE_SAMPLE_DATA", "SNOWFLAKE_LEARNING_DB"})
               for grant in grants):
            raise RuntimeError("The Snowflake PUBLIC role exposes shared account resources")
        cur.execute("SHOW NETWORK POLICIES")
        columns = [column.name.lower() for column in cur.description]
        if not any(dict(zip(columns, row)).get("name") == policy.upper() for row in cur.fetchall()):
            raise RuntimeError("The benchmark Snowflake user network policy does not exist")


def begin_snowflake_grading(admin, database, credential, public_key, policy):
    user = grading_user_name(database)
    marker = attempt_marker(database)
    with admin.cursor() as cur:
        if not _existing_owned(cur, database)["user"]:
            raise RuntimeError("Development Snowflake identity is missing")
        cur.execute(f"ALTER USER {quote_identifier(credential['user'])} SET DISABLED = TRUE")
        cur.execute(
            f"CREATE USER {quote_identifier(user)} TYPE = SERVICE RSA_PUBLIC_KEY = {_quote_literal(public_key)} "
            f"DEFAULT_ROLE = {_quote_literal(credential['role'])} "
            f"DEFAULT_WAREHOUSE = {_quote_literal(credential['warehouse'])} COMMENT = {_quote_literal(marker)}"
        )
        if policy:
            cur.execute(f"ALTER USER {quote_identifier(user)} SET NETWORK_POLICY = {quote_identifier(policy)}")
        cur.execute(f"GRANT ROLE {quote_identifier(credential['role'])} TO USER {quote_identifier(user)}")
    return {**credential, "user": user}
