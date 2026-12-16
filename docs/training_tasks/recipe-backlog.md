# Recipe backlog · 100 proposed business requirements

[Recipe generation](10-task-recipe-generation.md) · [Difficulty profiles](11-difficulty-scoring.md) · [Split and duplicate checks](15-deduplication-contamination.md) · [Roadmap](18-implementation-roadmap.md)

Use each ID to track a design through review. These are **ideas**, with one distinguishing test apiece. They have no presumption of executable support, source approval, empirical difficulty or membership in distinct solution clusters. The counts mirror the target allocation. One hundred proposals will likely yield fewer than 100 eligible tasks.

**Sources.** The [catalog](data-sources.md) defines BTS (flights), MB (MusicBrainz), OA (OpenAlex), OFF (Open Food Facts), OSM (linked places) and WD (Wikidata). Verify **every** required field, relationship and permission under [09](09-source-profiling.md) before binding. Skip unsupported mappings. A `+S` suffix calls for explicitly simulated context such as a feed, policy, control, clock or incident. Document those inputs separately from observed records. All witness examples below are constructed tests.

## ELT · 25 · `combined`

Load the declared feeds and verify the resulting reports. Each proposed join or field expansion requires complete groups.

| ID | Source | Required result | Distinguishing test |
| --- | --- | --- | --- |
| ELT01 | BTS | Join departures to the latest eligible station reading and summarize airport-days. | Drop a future reading while retaining an unmapped departure. |
| ELT02 | BTS+S | Resolve airport station reassignment intervals before matching observations. | A departure at handover uses the new station. |
| ELT03 | BTS+S | Merge revised flight schedules into a per-flight revision history. | An older revision arriving last cannot undo a cancellation. |
| ELT04 | BTS+S | Convert local departure clocks to UTC with an airport offset history. | Two identical repeated-hour clocks map to distinct instants. |
| ELT05 | BTS+S | Split aircraft ground intervals across airport service days. | A midnight crossing preserves total minutes across both days. |
| ELT06 | MB | Assemble ordered release tracklists across physical media. | Two discs both containing track 1 retain both positions. |
| ELT07 | MB | Rebuild display credits from ordered artist fragments and join phrases. | Repeated artists and distinct punctuation survive. |
| ELT08 | MB+S | Resolve a chain of merged recording IDs for downstream references. | A three-hop redirect resolves once and a cycle goes to review. |
| ELT09 | MB | Expand partial release dates into earliest and latest possible dates. | February 2024 with unknown day ends on the 29th. |
| ELT10 | MB+S | Join regional license periods to releases and publish uncovered intervals. | Overlapping licenses leave a genuine gap at the end. |
| ELT11 | OA | Normalize work authorships and affiliation lists independently. | One author with two affiliations still has one author position. |
| ELT12 | OA | Build directed citation edges and an unresolved-reference report. | A reference outside the snapshot stays unresolved. |
| ELT13 | OA+S | Apply corrections to partitioned publication snapshots and publish removals. | Absence from a partial update does not delete a work. |
| ELT14 | OA+S | Reconcile DOI and internal-ID mappings into an identifier crosswalk. | A normalized DOI matching two works remains ambiguous. |
| ELT15 | OFF+S | Convert nutrition amounts from several units to a common mass basis. | Milligrams per serving require both unit and serving-size conversion. |
| ELT16 | OFF+S | Flatten ingredient trees while preserving parent paths and sibling order. | Two identically named leaves remain under different parents. |
| ELT17 | OFF+S | Normalize package multipacks into item counts and total declared quantity. | A six-pack of 330 ml yields 1,980 ml. |
| ELT18 | OFF+S | Publish localized product labels using ordered language fallbacks. | A missing regional label selects its base language before the global fallback. |
| ELT19 | OFF+S | Resolve supplier-specific product IDs into canonical barcode mappings. | Identical supplier IDs in two namespaces identify different products. |
| ELT20 | OSM | Produce separate object-to-item and item-to-page bridges. | Two links of each kind must yield two records per bridge. |
| ELT21 | OSM+S | Assign geocoded items to reporting polygons using a published boundary rule. | A point on a shared edge belongs to exactly one region. |
| ELT22 | OSM+S | Merge multilingual page redirects into canonical article links. | Equal page numbers in two languages remain distinct. |
| ELT23 | WD | Flatten claims and qualifiers while preserving statement ownership. | Two claims for one property retain their own qualifiers. |
| ELT24 | WD+S | Convert quantities through a unit reference with affine transformations. | A temperature conversion requires an offset as well as a scale. |
| ELT25 | WD+S | Reconstruct entity memberships from validity-qualified claims. | A lapsed membership disappears and a later renewal begins separately. |

## Analytics and modeling · 20 · `combined`

Declare the metric and the required reporting grain. Test values and model constraints independently.

| ID | Source | Required result | Distinguishing test |
| --- | --- | --- | --- |
| ANA01 | MB | Measure label activity and select its largest release. | A repeated catalog credit leaves both counts unchanged. |
| ANA02 | MB | Allocate track volume fractionally across distinct credited labels. | Two labels sharing three tracks each receive 1.5. |
| ANA03 | MB | Measure distinct recording reuse across releases. | Three track occurrences on two releases count as reuse across two. |
| ANA04 | MB | Identify each artist's longest consecutive active-year streak. | Two releases in one year cannot bridge a missing year. |
| ANA05 | MB | Publish collaboration counts for unordered artist pairs. | Reversed credit order maps to the same pair. |
| ANA06 | OA | Measure author retention by first-publication cohort. | An inactive intermediate year stays in the denominator. |
| ANA07 | OA | Compute each institution's h-index from distinct affiliated works. | Two authors at one institution cannot duplicate a work. |
| ANA08 | OA | Calculate self-citation shares using overlapping author sets. | Two shared authors still imply one self-citing edge. |
| ANA09 | OA | Compute field-normalized citation impact within publication year. | A zero-mean peer group yields an undefined ratio. |
| ANA10 | OA | Estimate topic concentration from publication shares. | A balanced two-topic portfolio has squared shares summing to 0.5. |
| ANA11 | BTS | Calculate route reliability with cancellations included in scheduled volume. | A cancelled departure with no delay still affects reliability. |
| ANA12 | BTS | Measure excess departure delay against each route's preceding seven calendar days. | A gap of eight days excludes the prior flight. |
| ANA13 | BTS+S | Attribute downstream delay propagation along aircraft rotations. | A plane swap breaks propagation despite a shared flight number. |
| ANA14 | BTS | Estimate carrier delay percentiles by airport. | An even sample distinguishes linear interpolation from nearest rank. |
| ANA15 | BTS | Find seasonal direction imbalances on airport pairs. | A route with no return flights retains a zero reverse count. |
| ANA16 | OFF | Summarize nutrition completeness at category and parent levels. | A product in two sibling categories counts once at the parent. |
| ANA17 | OFF+S | Measure net assortment growth from complete catalog snapshots. | One addition plus one removal leaves net growth zero. |
| ANA18 | OSM | Report article coverage across a required language set. | Pages in unrelated languages cannot close a required gap. |
| ANA19 | OSM | Measure agreement between place identifiers on linked projects. | Two agreeing projects and one conflicting project trigger disagreement. |
| ANA20 | WD | Measure property co-occurrence lift over eligible items. | Repeated claims do not inflate the joint population. |

## dbt debugging · 15 · `seeded_regression`

Provide a compiling broken starter. For each defect below, also declare an unaffected report or behavior that must stay correct.

| ID | Source | Repair requirement | Distinguishing test |
| --- | --- | --- | --- |
| DBT01 | OA | Stabilize top-20 membership while preserving full-year totals. | Equal citations straddling rank 20 require textual ID order. |
| DBT02 | OA | Correct a cumulative paper count that peers share incorrectly. | Two papers on the same date receive sequential counts. |
| DBT03 | OA | Repair a three-valued exclusion predicate for withdrawn works. | A NULL in the withdrawal feed must not erase eligible papers. |
| DBT04 | MB | Repair a join missing the release component of a local track key. | Repeated local positions in different releases cannot cross-match. |
| DBT05 | MB | Correct duration averaging after a many-to-many credit expansion. | Adding a credit cannot change the release mean. |
| DBT06 | MB | Preserve artists with no qualifying releases after a date filter. | An artist with only old releases remains with a zero count. |
| DBT07 | BTS | Fix ISO week grouping at the calendar-year boundary. | A late December flight belongs to the following ISO year. |
| DBT08 | BTS | Repair a clock subtraction when an actual arrival rolls past midnight. | A 23:55 to 00:15 journey lasts 20 minutes. |
| DBT09 | BTS | Correct a shared macro that treats delay zero as missing. | An on-time flight contributes to sample size. |
| DBT10 | OFF | Fix joins that coerce product codes to integers. | Codes 007 and 7 must map to different products. |
| DBT11 | OFF+S | Fix a metric that rounds line amounts before summing. | Three values of 0.004 total 0.01 after rounding. |
| DBT12 | OFF | Correct the denominator of a nullable product-attribute coverage metric. | A category with no recorded values still reports 0% coverage. |
| DBT13 | OSM | Repair a union that discards repeated source occurrences needed for an audit. | Two identical imports contribute two observations. |
| DBT14 | WD | Correct precedence between preferred and deprecated claims. | A newer deprecated claim cannot outrank an eligible preferred one. |
| DBT15 | WD | Repair recursive ancestry that counts multiple paths as different ancestors. | A shared ancestor reached through two parents counts once. |

## Data quality · 10 · `combined`

Classify individual records and reconcile the affected groups against independent controls. No repair writes are implied.

| ID | Source | Detection and reconciliation requirement | Distinguishing test |
| --- | --- | --- | --- |
| QUA01 | OFF+S | Flag missing or repeated trimmed codes and balance each delivery. | Replacing one valid code with a duplicate preserves received count. |
| QUA02 | OFF+S | Reconcile signed product quantities against supplier control totals. | Equal row counts hide a reversed return sign. |
| QUA03 | OFF+S | Identify failed check digits and reconcile accepted barcode classes. | A single digit substitution preserves length and format. |
| QUA04 | BTS+S | Identify overlapping gate assignments and reconcile occupied minutes. | Touching endpoints do not conflict, but a nested booking does. |
| QUA05 | BTS+S | Detect gaps in station reporting and balance expected observation slots. | Two readings within one slot cannot compensate for a missing slot. |
| QUA06 | MB+S | Flag track-sequence holes per medium and reconcile declared track totals. | Positions 1, 2, 2, 4 have the right count but lack 3. |
| QUA07 | MB+S | Flag invalid royalty allocations and reconcile each release to its contract. | A negative share can be hidden in a total of 100%. |
| QUA08 | OA+S | Flag references predating the cited work and balance citation batches. | An approved preprint exception remains eligible. |
| QUA09 | OSM+S | Detect one object mapped to mutually exclusive place IDs and reconcile map coverage. | Repeated links to the same item are harmless. |
| QUA10 | WD+S | Flag mutually inconsistent start and end claims and reconcile valid intervals. | Dates from separate statement groups must never be paired. |

## Incremental loading · 10 · `live_cdc`

Run each change sequence against persisted state, retry committed deliveries and interrupt a transaction. Check state, idempotency and restart behavior independently.

| ID | Source | Required live state transition | Distinguishing test |
| --- | --- | --- | --- |
| CDC01 | OFF+S | Apply late changes, tombstones and genuine product reactivation. | An older update cannot resurrect a deleted product. |
| CDC02 | OFF+S | Apply sparse product patches with field presence tracking. | An omitted field stays unchanged while explicit NULL clears it. |
| CDC03 | OFF+S | Maintain version intervals after retroactive product reclassification. | A late version splits an existing interval without overlap. |
| CDC04 | BTS+S | Maintain event-time airport windows with a defined correction horizon. | An in-horizon late flight revises a closed result exactly once. |
| CDC05 | BTS+S | Move flight totals between service days after a schedule correction. | A moved flight decrements its old bucket and increments its new one. |
| CDC06 | OA+S | Apply citation retractions to live reference counts. | Removing one of two independent sources preserves the remaining citation. |
| CDC07 | OA+S | Resolve pending author links as dimension records arrive. | A child arriving before its author eventually resolves without a duplicate. |
| CDC08 | MB+S | Apply multi-record release transfers atomically. | An interruption between debit and credit cannot expose half a transfer. |
| CDC09 | OSM+S | Resume independent ordered change feeds from per-shard cursors. | A fast shard cannot advance another shard past unprocessed rows. |
| CDC10 | WD+S | Maintain a materialized dependency graph after removing edges. | Removing one path leaves descendants reachable through another path. |

## Orchestration · 8 · `live_recovery`

Execute the repair, verify recovered output and inspect write traces for unaffected partitions. Include interruption and repeat runs.

| ID | Source | Required recovery operation | Distinguishing test |
| --- | --- | --- | --- |
| ORC01 | BTS+S | Backfill missing, failed and stale reporting dates selectively. | A healthy date between two failed days receives zero writes. |
| ORC02 | BTS+S | Recover a day only after all upstream airport partitions are complete. | One missing upstream blocks publication while independent days progress. |
| ORC03 | OFF+S | Resume a paginated catalog import at a committed page boundary. | Failure after page commit but before acknowledgement must not append twice. |
| ORC04 | OFF+S | Rebuild a failed snapshot in isolation and swap it into service atomically. | Readers retain the previous complete version until publication. |
| ORC05 | MB+S | Repair only descendants of a corrupted release index in a dependency graph. | Two paths to the same downstream report trigger a single rebuild. |
| ORC06 | OA+S | Recover an interrupted schema migration with resumable unit checkpoints. | Already converted shards retain their stored bytes. |
| ORC07 | OSM+S | Reassign stalled partition owners using versioned leases. | A delayed worker with an expired lease cannot overwrite its replacement. |
| ORC08 | WD+S | Retry temporary failures and isolate permanent malformed partitions. | A malformed partition reaches quarantine once without blocking valid siblings. |

## Optimization · 7 · `timed_regression`

Require exact outputs, a calibrated slow baseline and the published speed target on both timed inputs. Each witness targets an attractive but incorrect shortcut.

| ID | Source | Required report and bottleneck | Distinguishing test |
| --- | --- | --- | --- |
| OPT01 | OSM | Reduce object–page multiplication while counting both link sets. | A node and way sharing an ID count separately. |
| OPT02 | BTS | Speed up rolling interval overlap reports over dense airport schedules. | A flight spanning the entire window still contributes occupied time. |
| OPT03 | OA | Accelerate exact per-venue median citation reporting under heavy skew. | Even group size requires both middle observations. |
| OPT04 | OFF | Reduce repeated category scans for multi-level nutrient distributions. | Averaging category averages gives the wrong parent result. |
| OPT05 | MB | Speed up matching a recording to its earliest qualifying release. | A withdrawn earlier release must be skipped. |
| OPT06 | WD | Limit recursive expansion in bounded minimum-hop relationship reports. | A longer path discovered first must lose to a later shorter path. |
| OPT07 | OA | Reduce pair generation when finding authors sharing multiple venues. | Several publications in one venue still establish only one shared venue. |

## Governance · 5 · `policy_output`

Enforce publication policy, verify complete permitted output and check exact source lineage. Use synthetic restrictions and harmless sentinel values.

| ID | Source | Required publication behavior | Distinguishing test |
| --- | --- | --- | --- |
| GOV01 | WD+S | Publish allowed attributes with winning-claim lineage. | Two claims have equal values but only one supplies the winner. |
| GOV02 | OFF+S | Suppress derived labels with any blocked contributing ingredient. | A prohibited indirect input suppresses its downstream label. |
| GOV03 | BTS+S | Publish airport aggregates subject to minimum group size and complementary suppression. | A total and visible sibling would reveal a small suppressed cell. |
| GOV04 | OA+S | Enforce release embargoes using reporting time and document version. | An embargoed revision cannot replace a permitted earlier version. |
| GOV05 | OSM+S | Emit region-approved location precision with a record of the applied policy. | A boundary item uses the stricter overlapping region's precision. |

## Refill a short category

Track each ID through profiling, binding, independent oracle construction, mutation tests, difficulty registration, calibration and duplicate review. If two IDs collapse to one solution, count at most one representative globally. Record the actual deficit by category and mode. Inspect the failure reason before adding work. For missing source evidence, try another approved projection. For equivalent solutions, design a new obligation with a test that the old solution fails. For missing runtime evidence, build the runner first. Assign a fresh backlog ID and repeat review. Never inflate coverage by changing names, seeds, data size or thresholds alone.
