wo# Methane Expert Dual-Engine Routing Plan

## Goal

Build a methane-domain intelligent application that uses:

- `PostgreSQL` as the fact engine
- `Neo4j` as the relationship engine
- a router agent to decide which engine should answer a question

This keeps the current SQL workflow useful while creating a clear path for graph-enhanced reasoning.

## Engine Roles

### PostgreSQL

Use PostgreSQL for questions whose core operation is:

- filtering
- aggregation
- ranking
- comparison
- trend analysis

Typical query patterns:

- `WHERE + GROUP BY + SUM + ORDER BY`
- annual trend analysis
- threshold filtering
- top-N facility ranking
- state/county based statistics

Typical problem classes:

- facility list under conditions
- yearly CH4 totals in a region
- top emitters in a state/county/year
- trend comparison between years or regions

### Neo4j

Use Neo4j for questions whose core operation is:

- multi-hop traversal
- path finding
- neighborhood expansion
- structural dependency reasoning
- explanation through connected entities

Typical graph patterns:

- facility -> company
- facility -> county -> basin
- facility -> pipeline -> compressor -> gathering system
- facility -> monitoring record -> remote sensing anomaly
- facility -> nearby sensitive receptor

Typical problem classes:

- upstream/downstream relationship tracing
- nearby connected high-emission facilities
- anomaly explanation using multiple linked entities
- path-based recommendation and investigation priority
- key node / bridge node / community discovery

## Suggested Question Routing

### SQL-first routes

These should continue to use the current SQL PEER chain as the primary engine.

- `Q1_REGION_TIME_FILTER`
- `Q2_TYPE_FILTER`
- `Q3_THRESHOLD_RANKING`
- `Q4_TIME_TREND`
- `Q5_REGION_TYPE_COMPARISON`
- `Q6_SPATIAL_LOCATION`

Reason:

These are still mainly fact-table questions.

### Neo4j-first routes

These are better handled by a future graph chain.

- `Q7_SPATIAL_NEARBY`
- `Q9_MISSING_ANOMALY_EXPLANATION`
- `Q11_MONITORING_VALIDATION`
- `Q12_CONFLICT_UNCERTAINTY`

Reason:

These routes naturally require neighborhood expansion, link analysis, or multi-source explanation.

### Hybrid routes

These should use both engines and then merge the result.

- `Q8_RESULT_TRACEABILITY`
- `Q10_ACTION_PRIORITIZATION`

Reason:

They usually need both:

- SQL facts: emission totals, trend changes, ranking
- graph context: connected infrastructure, monitoring evidence, affected neighborhood, dependency chain

## Recommended Multi-Agent Design

### 1. Router Agent

Responsibilities:

- classify the user question
- decide execution mode: `sql_only`, `graph_only`, `hybrid`
- inject route metadata into downstream stages

Suggested output:

```json
{
  "route_code": "Q10_ACTION_PRIORITIZATION",
  "engine_mode": "hybrid",
  "reason": "question asks for both ranking and action recommendation"
}
```

### 2. SQL Fact Agent

Responsibilities:

- answer fact-oriented questions using PostgreSQL
- perform schema grounding
- generate and validate SQL
- return auditable tabular evidence

Current project status:

- already implemented in `methane_expert_app`

### 3. Graph Relation Agent

Responsibilities:

- answer relation-oriented questions using Neo4j
- translate question into Cypher
- run path / neighborhood / relation queries
- explain linked evidence in plain Chinese

Suggested initial graph tools:

- `list_neo4j_labels_tool`
- `list_neo4j_relations_tool`
- `query_neo4j_cypher_tool`

### 4. Fusion / Expressing Agent

Responsibilities:

- merge SQL facts and graph evidence
- produce one final answer
- state clearly which engine supplied which evidence
- keep unit and scope consistent

### 5. Reviewing Agent

Responsibilities:

- check contradiction between SQL and Neo4j evidence
- check missing units, missing time scope, or unsupported inference
- score final answer quality

## Suggested Execution Modes

### Mode A: SQL only

Flow:

`Question -> Router -> SQL Planning -> SQL Execution -> Expressing -> Reviewing`

Use when:

- only fact aggregation is needed

### Mode B: Neo4j only

Flow:

`Question -> Router -> Graph Planning -> Cypher Execution -> Expressing -> Reviewing`

Use when:

- relation traversal is the main task

### Mode C: Hybrid

Flow:

`Question -> Router -> SQL Fact Branch + Graph Relation Branch -> Fusion -> Reviewing`

Use when:

- decision support or explanation needs both facts and relations

## Data Modeling Advice For Neo4j

Neo4j should not be a plain copy of SQL rows. Its value comes from explicit graph structure.

Suggested node types:

- `Facility`
- `FacilityYear`
- `Company`
- `County`
- `State`
- `Basin`
- `Pipeline`
- `GatheringStation`
- `CompressorStation`
- `ProcessingPlant`
- `MonitoringEvent`
- `RemoteSensingHotspot`

Suggested relationships:

- `LOCATED_IN`
- `BELONGS_TO`
- `CONNECTED_TO`
- `UPSTREAM_OF`
- `DOWNSTREAM_OF`
- `OBSERVED_BY`
- `NEAR_TO`
- `PART_OF`
- `SAME_OPERATOR_AS`

## Innovation Points For Thesis

This architecture can support several engineering-oriented innovation claims.

### 1. Dual-engine methane QA architecture

Use relational and graph databases together instead of forcing one database to solve all tasks.

### 2. Question-aware routing

Route methane-domain questions to the most suitable engine rather than using a single generic NL2SQL flow.

### 3. Explainable evidence fusion

Final answers can explicitly separate:

- fact evidence from SQL
- relation evidence from graph traversal

### 4. Action-oriented reasoning

Move beyond "what happened" into "what should be investigated first" using graph connectivity plus emission intensity.

## Practical Implementation Order

To reduce implementation risk, build in this order:

1. keep current SQL app as the stable baseline
2. add a simple `engine_mode` field into router output
3. create a minimal Neo4j wrapper and one Cypher test tool
4. implement `graph_only` handling for one route first
5. implement `hybrid` handling for `Q10_ACTION_PRIORITIZATION`
6. add fusion logs showing SQL evidence and graph evidence separately

## First Routes To Upgrade With Neo4j

Recommended order:

1. `Q7_SPATIAL_NEARBY`
2. `Q11_MONITORING_VALIDATION`
3. `Q12_CONFLICT_UNCERTAINTY`
4. `Q10_ACTION_PRIORITIZATION`

Reason:

These routes will show graph value most clearly and are easier to defend as innovation in a thesis.

## Current Recommendation

For the current stage of your project:

- keep PostgreSQL as the primary execution engine
- keep the existing PEER chain as the baseline pipeline
- treat Neo4j as a second engine for relation-heavy routes
- do not migrate all current SQL problems into Neo4j

That gives you a stable engineering baseline and a clear, defensible expansion path.
