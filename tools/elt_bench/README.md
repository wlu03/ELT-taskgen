# ELT-Bench evaluation

The live runner requires an attested Linux Docker host and a dedicated Snowflake
benchmark environment. Use a fresh evaluation directory with the frozen
`inputs`, `private`, `readiness.json`, and `source_canary` from the prepared roster.
SWE-agent reads `ANTHROPIC_API_KEY` on the host. Install the pinned
connector with `uv sync --frozen --extra runtime-snowflake` for live runs.
The offline checks below use the base `uv sync --frozen` installation.

## Check the scoped solver workspace

Use `--agent swe` explicitly. The current isolation checks qualify only
this worker. Keep the reference, private artifacts, evaluation notes and
run history outside the solver mount. The [SWE prompt](swe_worker.py)
uses the native tool footer and the scoped job helper. The worker uses
the assigned key file for Snowflake and masks credentials in tool output.

Run these checks from the ELT-taskgen root with the sibling ELT-Bench
checkout and the frozen public roster. They use synthetic credentials
and temporary workspaces. They do not contact a warehouse or a model.

```bash
.venv/bin/python -m unittest discover -s tests -p test_scoped_agent_startup.py
inputs=runs/new50_population_ablation_20261119/elt_bench_swe_opus47/inputs
.venv/bin/python benchmarks/scoped_startup.py "$inputs" \
  --reference benchmarks/results/scoped-startup.json
```

The [input check](../../benchmarks/results/scoped-startup.json) stages
all 50 tasks with their 623 stream schemas and 210 model definitions.
It checks that shared instructions, field references and helpers agree,
and compares the task content with the release. The copies omit the
maintainer index, old catalog row counts and grading language. They keep
the destination requirement and the task-specific business rules.
The installer prepares these notes before invoking the SWE runner. The audit
also checks that the runner copies the installed instructions verbatim.

In the solver workspace, `python /workspace/sync_jobs.py trigger` starts
a job for each active connection without one. Use `--retry-failed` after
repairing a terminal failure. This leaves successful and pending jobs
alone. `python /workspace/sync_jobs.py status` checks the latest sync per
active connection. Exit 0 confirms all succeeded, 1 indicates an error
and 2 means there are pending or unstarted jobs. Use fresh connections
per attempt. The installer removes the older unscoped checker.

## Qualify the runtime

The qualification record covers the installer, worker, shared agent
helpers and released inputs. After changing those files, run the
model-free reference canary again before any paid run. A passing offline
check alone cannot qualify the live environment.

Configure the following before running the preflight:

- Shared Airbyte publishes its administration endpoints on loopback. Keep the
  patched File connector on the Airbyte node and set
  `ELT_EVAL_FILE_CONNECTOR_DIGEST` to the reviewed OCI manifest digest.
- Create `elt-cloud-egress` as an internal Docker bridge with
  `com.docker.network.bridge.host_binding_ipv4=127.0.0.1`. Connect a trusted proxy
  as `elt-egress:3128`, set `ELT_EVAL_EGRESS_PROXY_CONTAINER` to its container
  name, and allow only the required Snowflake destinations. Both private
  networks must deny direct public DNS and network egress. The agent can read
  the local API and flat-file fixtures directly. Airbyte handles the database
  and S3 fixtures on its separate source network.
- The Linux controller reaches SWE-ReX on the agent's private bridge address.
  The agent container has no published control port.
- Set `ELT_EVAL_SNOWFLAKE_HOST` to the exact benchmark account hostname and
  `ELT_EVAL_SNOWFLAKE_NETWORK_POLICY` to the user-level policy for the approved
  runner and Airbyte egress. The inherited `PUBLIC` role must have no access to
  shared warehouses, compute pools, or application data.
- Build `tools/elt_bench/SWE.Dockerfile` using digest-pinned `SWE_BASE_IMAGE`
  and `TERRAFORM_IMAGE` build arguments. The image installs SWE-ReX at build
  time and must support the host user's numeric UID and GID. Scan the built image
  and set `ELT_EVAL_SWE_IMAGE` to its reviewed digest. Set the pinned Terraform
  and dbt runner images.

Verify the host and run the five-backend reference. The reference uses the same
private development and grading paths with zero model calls.

```sh
.venv/bin/python tools/elt_bench/run_batch.py /path/to/evaluation --agent swe --preflight-only
.venv/bin/python tools/elt_bench/attempt.py /path/to/evaluation /path/to/evaluation/environment_qualification --agent swe --reference-canary
.venv/bin/python tools/elt_bench/run_batch.py /path/to/evaluation --agent swe --run-first --canary task-01 --canary-only
```

Review the agent canary before omitting `--canary-only` to release the rest of the
roster. Set `ELT_BENCH_DIR` and `ELT_SWE_PYTHON` if the checkout and worker
environment live outside the local layout.

### Docker Desktop development evaluation

Use `--docker-desktop` on both entrypoints for a local SWE-agent end-to-end
run. The local runner uses a loopback relay for SWE-ReX and the scoped Airbyte
gateway. Agent and grading containers use separate private networks and get
Snowflake access through the relay. This lane records Docker Desktop as its
deployment environment. It uses the existing lab Airbyte instance and
inherits the Snowflake account's `PUBLIC` grants.

Set `ELT_EVAL_SWE_IMAGE` and `ELT_EVAL_FILE_CONNECTOR_DIGEST` in the
environment or in `desktop_config.json` at the evaluation root. Run the
model-free reference first and start the paid queue with
`--run-first --canary task-01`. The queue pauses every five tasks and stops
early for infrastructure errors. After inspecting a checkpoint, pass
`--reviewed-through 5` (or the latest reviewed multiple of five) to continue.

The Airbyte host needs the patched File connector image before running tasks
with flat-file sources. Build and import the image into the Airbyte node:

```sh
docker build -t ghcr.io/wlu03/elt-taskgen-source-file:0.6.0-ca-temporal1 runtime-images/source-file
docker save ghcr.io/wlu03/elt-taskgen-source-file:0.6.0-ca-temporal1 |
  docker exec -i airbyte-abctl-control-plane ctr --namespace k8s.io images import -
```
