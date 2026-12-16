# 01 · End-to-end ELT

[All eight guides](README.md) · **25 of 100 proposed tasks** · Example `bts_flight_weather`

Test whether an agent can connect three different backends and preserve the grain of a time-sensitive join. The daily report depends on the flight-level result.

**Completion rule.** Run this as one project. The attempt succeeds when all three streams load and both required reports pass on every hidden population.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> Operations wants the last weather observation available at each scheduled departure. Load all three feeds. Publish a flight report and an airport-day summary. A flight still counts when its airport has no station or the observation is too old.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `flights` | PostgreSQL | One row per flight. All departures have a scheduled time. |
| `airport_station` | Flat file (CSV) | At most one mapping per airport. Some origins are absent. |
| `observations` | REST API | One weather reading per observation ID. Times can tie. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/flights.csv`**

```csv
column_name,column_description
flight_id,Text. Unique flight identifier.
origin,Text. Departure airport code.
scheduled_utc,Timestamp. Scheduled departure in UTC.
```

**`schemas/airport_station.csv`**

```csv
column_name,column_description
airport,Text. Airport code.
station_id,Text. Weather station.
```

**`schemas/observations.csv`**

```csv
column_name,column_description
obs_id,Integer. Unique reading ID.
station_id,Text. Weather station.
observed_utc,Timestamp. UTC observation time.
temp_c,Decimal. Air temperature in degrees Celsius.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: flight_weather
  description: One row per flight, including unmatched flights.
  columns:
  - name: flight_id
    description: Unique source flight ID.
  - name: obs_id
    description: Latest reading at the mapped station from 90 minutes before scheduled departure through departure,
      both endpoints included. For equal times select the smallest observation ID. NULL if absent.
  - name: temp_c
    description: Temperature for that reading. NULL when there is no match.
- name: airport_day
  description: One row per origin and scheduled UTC date represented in flights.
  columns:
  - name: origin
    description: Departure airport.
  - name: flight_date
    description: UTC date of scheduled departure.
  - name: flights
    description: Number of departures.
  - name: matched
    description: Departures with a qualifying observation.
  - name: mean_temp_c
    description: Mean temperature across matched departures rounded to two decimals. NULL if none match.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `flight_weather` | `flight_id` | 5 |
| `airport_day` | `origin`, `flight_date` | 3 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [Arimancy/bts-flights-weather](https://huggingface.co/datasets/Arimancy/bts-flights-weather)

Split the flight panel, airport reference and station observations into three services. Remove prejoined weather fields. Use a stable flight key, one station per mapped airport, and UTC event times. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `BTS`. Example files at [b6888c82](https://huggingface.co/datasets/Arimancy/bts-flights-weather/tree/b6888c82f0036d6927687f8fabe492af11e3d49f) include [airports_reference.csv](https://huggingface.co/datasets/Arimancy/bts-flights-weather/blob/b6888c82f0036d6927687f8fabe492af11e3d49f/airports_reference.csv), [part-0.parquet](https://huggingface.co/datasets/Arimancy/bts-flights-weather/blob/b6888c82f0036d6927687f8fabe492af11e3d49f/flights_weather/year%3D2025/part-0.parquet), [airport_hourly_weather.parquet](https://huggingface.co/datasets/Arimancy/bts-flights-weather/blob/b6888c82f0036d6927687f8fabe492af11e3d49f/airport_hourly_weather.parquet).

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: departure_weather_v1
task_id: bts_flight_weather
objective: build
starter: provider
evaluation: combined
scoring:
  stages: [ingestion, transformation]
  requires:
    transformation: [ingestion]
required_marts:
- flight_weather
- airport_day
source: Arimancy/bts-flights-weather
```

### Implementation sequence

1. **Prepare the split.** Use the flight panel, airport reference and hourly station file. Strip the vendor-provided weather join from the flight stream. Include observation history for the full 90 minutes preceding the earliest chosen departure. Preserve UTC across local-midnight boundaries.
2. **Bind the inputs.** Require unique non-null flight and observation IDs. Validate at most one station per airport. Do not force every origin to match the directory. Derive stable integer observation IDs before splitting, recording the key mapping privately. Refuse ambiguous local timestamps unless the projection has a documented UTC convention.
3. **Build the plans.** Use `generation/advanced_plan.py` and its historical-as-of recipe for the temporal join pattern. Add the inclusive age limit and a deterministic secondary ordering. Keep the departure even when no reading qualifies. Feed the selected reading into a second aggregation by origin and UTC date.
4. **Check the daily figures independently.** For each flight, scan candidate readings at its mapped station, choose the greatest eligible time and the smallest ID at that time. Aggregate this per-flight list in a separate implementation. Do not compute expected averages over distinct station readings.
5. **Exercise the load.** Serve at least two API pages. Put the winning observation on the second page. Confirm that the file mapping and PostgreSQL IDs survive the wire format, and make the incorrect single-page load fail the extraction check.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `bts_flight_weather` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `departure_weather_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). This example needs multiple outputs. The standard family helper appends a single mart. Build or extend the complete ordered mart list together, validate dependencies and test that each defect changes a graded output. Avoid extra unrelated default marts.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

Increase difficulty by adding a station reassignment interval. Put effective dates and interval endpoints in the public schema first. Use the station active at departure before searching for readings. A correct solution to the simpler task must fail a deliberately constructed reassignment.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE flights (
  flight_id VARCHAR PRIMARY KEY, origin VARCHAR NOT NULL,
  scheduled_utc TIMESTAMP NOT NULL
);
INSERT INTO flights VALUES
  ('F1', 'ATL', '2025-01-01 10:00:00'),
  ('F2', 'ATL', '2025-01-01 11:31:00'),
  ('F3', 'ATL', '2025-01-01 11:32:00'),
  ('F4', 'ZZZ', '2025-01-01 10:00:00'),
  ('F5', 'PDK', '2025-01-01 10:01:00');

CREATE TABLE airport_station (
  airport VARCHAR PRIMARY KEY, station_id VARCHAR NOT NULL
);
INSERT INTO airport_station VALUES ('ATL', 'S1'), ('PDK', 'S1');

CREATE TABLE observations (
  obs_id INTEGER PRIMARY KEY, station_id VARCHAR NOT NULL,
  observed_utc TIMESTAMP NOT NULL, temp_c DECIMAL(6,2) NOT NULL
);
INSERT INTO observations VALUES
  (13, 'S1', '2025-01-01 09:50:00', 15),
  (12, 'S1', '2025-01-01 09:50:00', 11),
  (14, 'S1', '2025-01-01 10:01:00', 20),
  (21, 'S2', '2025-01-01 10:00:00', 34);

CREATE VIEW flight_weather AS
SELECT f.flight_id, o.obs_id, o.temp_c
FROM flights AS f
LEFT JOIN airport_station AS a ON a.airport = f.origin
LEFT JOIN observations AS o
  ON o.station_id = a.station_id
 AND o.observed_utc BETWEEN f.scheduled_utc - INTERVAL '90 minutes'
                        AND f.scheduled_utc
QUALIFY row_number() OVER (
  PARTITION BY f.flight_id
  ORDER BY o.observed_utc DESC, o.obs_id ASC
) = 1;

CREATE VIEW airport_day AS
SELECT f.origin, CAST(f.scheduled_utc AS DATE) AS flight_date,
       count(*) AS flights, count(w.obs_id) AS matched,
       round(avg(w.temp_c), 2) AS mean_temp_c
FROM flights AS f
JOIN flight_weather AS w USING (flight_id)
GROUP BY f.origin, CAST(f.scheduled_utc AS DATE);
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "flight_weather": {
    "columns": ["flight_id", "obs_id", "temp_c"],
    "rows": [
      ["F1", 12, 11],
      ["F2", 14, 20],
      ["F3", null, null],
      ["F4", null, null],
      ["F5", 14, 20]
    ]
  },
  "airport_day": {
    "columns": ["origin", "flight_date", "flights", "matched", "mean_temp_c"],
    "rows": [
      ["ATL", "2025-01-01", 3, 2, 15.5],
      ["PDK", "2025-01-01", 1, 1, 20],
      ["ZZZ", "2025-01-01", 1, 0, null]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/01-end-to-end-elt.md <<'PY'
from collections import Counter
import datetime, decimal, json, re, sys
from pathlib import Path
import duckdb
text = Path(sys.argv[1]).read_text(encoding="utf-8")
def section(start, language):
    tail = text.split(start, 1)[1]
    return tail.split("```" + language + "\n", 1)[1].split("\n```", 1)[0]
def scalar(value):
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    return value
gold = json.loads(section("### Expected rows", "json"))
with duckdb.connect(":memory:") as db:
    db.execute(section("### Typed fixture and reference", "sql"))
    for name, table in gold.items():
        assert re.fullmatch(r"[a-z_][a-z_0-9]*", name)
        result = db.execute('SELECT * FROM "' + name + '"')
        assert [c[0] for c in result.description] == table["columns"], name
        actual = Counter(tuple(map(scalar, r)) for r in result.fetchall())
        assert actual == Counter(map(tuple, table["rows"])), name
        print(name, sum(actual.values()), "rows passed")
PY
```

## 4. Build the evaluator

**Development.** One flight departing at 10:00 has readings at 09:50 and 10:01. A second flight has an unmapped airport. Both flights must remain.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Select complete station histories for several departure days and at least one unmapped airport. | Match each departure once and reconcile daily counts to the raw flight count. |
| resampled | Select different airports and dates. Shuffle readings, change API page boundaries and reuse one station across origins. | A scan of eligible readings per departure reproduces the chosen IDs regardless of delivery order. |
| counterfactual | Separate the exact 90-minute, 91-minute, future-only and same-timestamp cases across flights. Include a window crossing UTC midnight. | Enforce both inclusive endpoints, smallest ID on ties, and daily grouping by departure date. |
| stress | Concentrate departures at one station with dense readings and tied times spread across pages. | Daily totals stay at flight grain, including repeated use of a reading by multiple flights. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Choose the nearest observation in either direction. | F1 picks future reading 14 instead of 12. |
| Exclude the lower time boundary. | F2 loses reading 14 at exactly 90 minutes. |
| Break timestamp ties by largest observation ID. | F1 picks 13 and raises the ATL mean from 15.50 to 17.50. |
| Use an inner join for station mappings. | F4 and the entire ZZZ daily row disappear. |
| Replace missing temperatures with zero before averaging. | ATL reports 10.33 instead of 15.50 and ZZZ reports zero instead of NULL. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(ingestion + transformation) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `ingestion` | All three streams load successfully with the expected raw row counts on all four hidden populations. |
| `transformation` | Ingestion passes and both `flight_weather` and `airport_day` match the reference. Each flight appears once, total departures reconcile and matched flights never exceed departures. |

**Example.** All streams load. The flight-level report passes, but the daily report drops an airport with no weather reading. The two stage results are 1 and 0, so the reward is **½**.

If ingestion fails, both stages score 0. A third reporting model would add another transformation check without changing the denominator. For a load-only ticket declare `[ingestion]` and score 0 or 1.

### Acceptance tests to add

Create `tests/test_bts_flight_weather.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] At 10:00 a 10:01 reading is ineligible. At 11:31 that reading is exactly 90 minutes old and qualifies.
- [ ] A station shared by two airports cannot cause cross-airport row multiplication. Sum of daily flight counts equals raw flight count.
- [ ] A day with no match still has a row, zero matched flights and a NULL mean.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with a single UTC station and two departures. Extend to repeated stations, time ties, missing mappings and pagination. Increase the number of independent feeds only after the base task is solvable.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Arrival weather | Use destination and actual arrival time, retaining cancelled flights with no match. | Matching on scheduled departure or dropping missing arrivals. |
| Alternate station coverage | Publish a ranked station mapping and require priority before recency among eligible stations. | Taking the latest reading across all stations. |
| Hourly delay exposure | Add delay minutes and report mean delay by UTC departure hour and temperature band, including unknown weather. | Averaging station-level means without weighting by flight count. |
