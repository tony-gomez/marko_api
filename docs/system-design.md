# System design: portfolio optimization service

Answer to Question 2 of Fintual's technical challenge. The implementation for Question 1 is described in the [README](../README.md).

The portfolio optimization service goes to production for users of the Fintual app with a simple architecture: several replicas of the API behind a load balancer, a PostgreSQL database for saved portfolios, and an audit and monitoring system.

Optimizations are short-lived operations that work with small volumes of data. With an expected load of 46 optimizations per second on average and 230 at peak, a few replicas are estimated to be enough to serve the traffic.

The design favors operational simplicity, availability and the ability to grow horizontally without changing the architecture. The estimates are based on the behavior of the current optimizer and on a representative usage scenario. Final sizing will be adjusted through load testing.

## Requirements

### Functional

1. An authenticated user sends a CSV of returns with `risk_level` and `max_weight`, and receives the optimal portfolio.
2. The user can save a result under a name.
3. The user can list their saved portfolios.
4. Every optimization produces an audit record. The record is sent without blocking the response, so it is best-effort: a failure can lose lines, and those losses are monitored.

Out of scope: editing, deleting or sharing portfolios, and providing market data.

### Non-functional

| Aspect | Target |
| --- | --- |
| Load | 46 optimizations per second on average and 230 at peak, with room for double that without a redesign |
| Latency | 95% of optimizations with representative files finish in under 300 ms on the server side, not counting the file transfer from the user's device |
| Availability | 99.9% per month; the service survives the loss of a replica or of a zone |
| Input limits | Initial limit of 5 MB per file, and configurable limits on assets and observations |
| Security | HTTPS, a valid token on every request, each user sees only their own portfolios, rate limits and input size limits |
| Durability | Daily database backup; audit log retained for years |
| Operations | Zero-downtime deploys, fast rollback, metrics and alerts |

## Assumptions

The whole design follows from these assumptions. If one changes, the numbers change and possibly the decisions.

| Assumption | Value | What it determines |
| --- | --- | --- |
| Who uses the service | Users already authenticated in the Fintual app | No user management is built; the API only validates the token the app provides |
| Users | 200,000 | The basis of the traffic estimate |
| Usage | 20 optimizations per user per day | Deliberately pessimistic: not everyone logs in every day |
| Peak | 5 times the average | The capacity the system must handle |
| Region | Latin America (Chile and Mexico) | A single cloud region is enough |
| Input | One CSV of daily returns per request, as in Question 1 | The endpoint's contract does not change |
| Typical file | 130 KB (12 assets, 2 years of data) | Bandwidth and audit log size |
| Cost of one optimization | 8 ms, measured with the 12-asset sample file | Initial estimate of compute capacity |
| Saved portfolios | Users save the ones they want, up to 50 | Database size |
| Audit | Optimizations are logged and the log is retained for years. The service recommends portfolios and does not execute orders, so losing a few lines is an accepted risk | The data that grows the most |

The 8 ms were measured on a local machine with the sample file, and include reading the CSV and optimizing. They do not include the real network or token validation. Before going to production, latency and resource usage will be validated with files of the maximum allowed size and with load tests of up to 460 requests per second, twice the peak.

The service integrates with Fintual's existing authentication and traffic protection mechanisms. If Fintual already has an authenticated gateway that provides this, that component is used before adding infrastructure.

The exact retention period for the audit log depends on each country's regulator and remains an open question.

## Estimates

What grows with usage is the audit log, not compute or the database. These are rough calculations, to get the order of magnitude of each thing.

### Traffic

| Figure | Calculation | Result |
| --- | --- | --- |
| Optimizations per day | 200,000 users × 20 | 4 million |
| Average | 4 million ÷ 86,400 seconds | 46 per second |
| Peak | 46 × 5 | 230 per second |
| File uploads at peak | 230 × 130 KB | 30 MB per second |
| Compute work at peak | 230 × 8 ms | 1.84 CPU-seconds per second, about 2 vCPU |

Each optimization takes about 8 ms with the reference file. Using that time as an approximation of CPU cost, the expected peak needs about 2 vCPU of effective work, and twice the peak about 4 vCPU.

This means the load can be served with a few moderately sized replicas; 2 to 4 vCPU per replica is a reasonable starting point. The service starts with at least two replicas in different zones, and autoscaling adds capacity. The minimum number of replicas is set mainly by availability.

The size and number of replicas are adjusted based on load tests, also accounting for request processing and the headroom needed during failures. The estimates are based on files representative of expected usage, not on every request using the maximum allowed size at the same time.

### Memory

The typical file holds about 500 observations of 12 assets. The returns matrix takes about 48 KB and the covariance matrix a little over 1 KB. Even counting intermediate structures and the overhead of the Python libraries, the volume of data per optimization is small. Containers with a few GB of RAM are expected to be enough, subject to validating usage under multiple concurrent requests.

### Storage

- **Database:** each saved portfolio takes about 1 KB. With 200,000 users and about 5 portfolios each, the table is around 1 GB. In the worst case, with the maximum of 50 per user, it reaches 10 GB.
- **Audit log:** each typical optimization leaves a line of about 700 bytes, and the size grows with the number of assets. At 4 million a day that is close to 3 GB daily, around 1 TB a year.

The file from each request is not stored, only its hash. Storing it would be about 500 GB a day.

## Data design

The system stores two things, in two different places: saved portfolios in a PostgreSQL table, and the audit log as log lines in object storage.

### `portfolios` table

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `user_id` | text | Comes from the token; the client never sends it |
| `name` | text | So the user can tell their portfolios apart |
| `risk_level` | numeric | Parameter used in the optimization |
| `max_weight` | numeric | Parameter used in the optimization |
| `weights` | jsonb | The weights per ticker, for example `{"SPY US Equity": 0.15}` |
| `request_id` | text | Id of the optimization, which the API returns in a response header; links the portfolio to its audit line |
| `file_sha256` | text | Hash of the file; lets us verify that a file is the same one that was used |
| `created_at` | timestamp | |

There is a single index, on `user_id` and `created_at`, because the only query is "this user's portfolios, newest first".

### Audit log

Each optimization produces a structured audit event, one JSON line, sent without blocking to the managed log service. Records are archived in object storage for long-term retention. It is not a table and nobody queries it online.

```json
{
  "timestamp": "2026-12-10T14:03:21Z",
  "request_id": "0381bfaf01a1420b",
  "user_id": "u_48213",
  "file_sha256": "9f2c...e1a7",
  "assets": 12,
  "observations": 501,
  "risk_level": 0.12,
  "max_weight": 0.15,
  "model_version": "markowitz-1.0",
  "status": "ok",
  "weights": {"SPY US Equity": 0.15, "IAUM US Equity": 0.15},
  "duration_ms": 8
}
```

With this line we can answer what was recommended to a user, when and with which parameters. Recomputing the result requires the original file, which the system does not keep: the hash only lets us verify that a file is the same one that was used.

This flow is best-effort and decoupled from the API response. If guaranteed delivery is required in the future, the persistence mechanism will be revisited.

## API design

There are three endpoints: the one from Question 1, unchanged, and two new ones for saved portfolios. All of them require the header `Authorization: Bearer <token>`.

| Endpoint | Input | Response |
| --- | --- | --- |
| `POST /optimize-portfolio` | Form with `file`, `risk_level` and `max_weight` | 200 with `{"optimal_portfolio": {...}}` |
| `POST /portfolios` | JSON with `name`, `risk_level`, `max_weight`, `weights`, `file_sha256` and `request_id` | 201 with the saved portfolio |
| `GET /portfolios` | None | 200 with the user's list, newest first |

There is also `GET /health`, without authentication, which the load balancer and the deploy use to know whether a replica is alive.

### API design decisions

- **The optimize contract does not change.** Anyone already integrating the Question 1 endpoint only adds the token.
- **No pagination.** The maximum of 50 portfolios per user means the list always fits in one response.
- **The client sends the weights back when saving.** This way the API does not have to remember earlier calculations and stays stateless. The cost is that a user could save weights that did not come from the optimizer, which only affects their own data.
- **No editing or deleting.** They are not in the requirements; they are added when the product asks for them.
- **A single error format.** Every error response is `{"detail": "..."}` with a message that says what to fix.

## High-level design

<img src="images/architecture.png" alt="Service architecture" width="560">

Dashed lines are outside the request path: if the audit log or monitoring fail, the request does not fail.

The API is the only component that serves requests, and it stores nothing. The database is only involved when saving or listing portfolios, and the audit log and monitoring receive data without blocking the response.

### The path of an optimization

![Path of an optimization](images/optimize-happy-path.png)

1. The Fintual app sends the file and the parameters over HTTPS, with the user's token.
2. The request passes the rate limits, and the load balancer picks a healthy replica in either zone.
3. The replica validates the token, checks the file size, turns it into a table of returns and runs the optimization.
4. The replica writes an audit line and responds with the weights.
5. If the user decides to save the result, the app calls `POST /portfolios` and the replica inserts it into PostgreSQL.

## Error and failure handling

The optimization does not depend directly on PostgreSQL or on audit storage.

### Request errors

<img src="images/request-errors.png" alt="Request errors" width="640">

The diagram shows the checks an optimization goes through, in order. The 503 is not in it because it only happens on `/portfolios`.

| Code | When | What the client does |
| --- | --- | --- |
| 401 | Missing or invalid token | Authenticates again |
| 413 | File larger than 5 MB | Sends a smaller file |
| 422 | Invalid file, invalid parameters or limits that cannot be met | Fixes it according to the message, which gives the minimum that would work |
| 429 | The rate limit was exceeded | Waits and retries |
| 500 | Unexpected error, including a solver failure | Retries; the response carries the request id for tracing |
| 503 | The database is not responding (only on `/portfolios`) | Retries later |

### Infrastructure failures

| Failure | What happens | How it recovers |
| --- | --- | --- |
| An API replica goes down | The load balancer detects that it no longer answers `/health` and stops sending it traffic. The requests it was serving fail | The container service starts another replica on its own. The client retries |
| A whole zone goes down | Replicas in the healthy zone keep serving traffic while capacity is recovered | The service tries to recover the lost capacity automatically |
| The primary database goes down | Saving and listing portfolios return 503. Optimizing keeps working | The database fails over automatically to the standby instance |
| The database responds slowly | Requests to `/portfolios` are cut off by a short timeout and return 503 | Hung connections do not pile up and affect everything else |
| A peak larger than expected arrives | Autoscaling adds replicas. Rate limits protect the available capacity | The extra replicas are removed when the load drops |
| A huge file arrives | The input limits reject it | Nothing to recover: the file is rejected before the optimizer runs |
| A faulty version is deployed | The new replicas do not pass `/health` and never receive traffic | The deploy rolls back on its own and the previous replicas keep serving |
| Shipping audit logs fails | The request does not fail, but lines can be lost. This is the risk accepted in the requirements | Possible losses are monitored by comparing logged lines against optimizations served |
| The whole region goes down | The service is offline | Requires a recovery procedure from the backups. It is an accepted risk |

### Why retrying is safe

Optimizing stores nothing in the database, so retrying an optimization does not modify saved portfolios. Saving a portfolio twice does create a duplicate, which is accepted for simplicity.

## Decisions and why

The criterion is the same for all of them: add a component only when an assumption or a requirement demands it.

### What is used

| Decision | Why |
| --- | --- |
| The API is stateless and all replicas are identical | Scaling means adding replicas, and losing one loses nothing |
| The same container from Question 1 | The optimization code already works and is tested; production changes what surrounds it, not the model |
| At least two replicas, in different zones | The average load fits in one. The second exists so that an outage does not take the service down |
| Managed load balancer | Distributes traffic, terminates HTTPS and takes a replica that does not respond out of rotation |
| Validate Fintual's token in the API | Users are already authenticated in the app; building another user system would be duplication |
| Rate limits through Fintual's protection mechanisms | They protect the service's capacity without adding shared state to the application |
| PostgreSQL for saved portfolios | It is one table with one simple query; a well-known relational database is the easiest to operate |
| A standby database replica, in another zone | It is for availability: if the primary fails, the other takes over without losing data |
| Audit as logs in object storage | It is 4 million lines a day that nobody queries online; there they cost very little and do not load the database. They are written without blocking the response: losing lines during a failure is accepted, in exchange for the optimization not depending on the audit log |
| Initial limit of 5 MB per file and configurable limits on assets and observations | They keep each request's resource usage bounded. They are adjusted based on performance tests and product needs |
| One region with two zones | Users are in Latin America; two zones cover the most likely failure |

### What is not used

| Component | Why not |
| --- | --- |
| Redis | It is for caching, sessions, queues or shared counters. There are no sessions (the token travels with every request), there are no queues, and rate limits are applied in front of the API |
| Result cache | Each user sends their own file, so almost no request repeats. Computing takes about 8 ms; the expected benefit of a cache does not justify its complexity |
| Storing each request's file in S3 | No requirement asks to recompute a result. The audit log already says what was recommended, when and with which parameters, and the hash lets us verify a file the user presents again. Storing them would be about 500 GB a day, close to 190 TB a year against 1 TB for the audit log, and would mean retaining and protecting user data |
| Queue and background workers | They are justified when a job takes seconds or minutes. With representative files, an optimization takes milliseconds |
| Sharding | It splits data that does not fit on one machine, or writes that one node cannot handle. Here the table reaches 10 GB in the worst case and receives very few writes |
| Read replicas | They are justified when reads saturate the primary database. Here reads are few: a user lists their portfolios a couple of times a day |
| Table partitioning | With a table of 10 GB at most and an index by user, queries are already direct |
| Kubernetes | It is for operating many services with different needs. Here there is a single stateless container, and a managed container service does the same with far less operational work |
| Microservices | Three endpoints fit in one service. Splitting them would add network hops, deploys and new failure modes without solving anything |
| Multiple regions | It doubles cost and data complexity. Losing an entire region is an accepted risk for this service |
| Own frontend | The interface is the Fintual app |

### When these decisions would change

- **Files with thousands of assets:** if execution times grow significantly, asynchronous processing would be evaluated.
- **Returns taken from Fintual's internal data instead of a file per user:** many requests would be identical and a cache would become worthwhile.
- **Storing every calculation in the database:** that would be 1.5 billion rows a year, and it would need partitioning by date.
- **Users outside Latin America or a stricter continuity requirement:** they would justify a second region.
- **Audit with guaranteed delivery:** if the regulator requires it, the persistence mechanism would have to be revisited, and the optimization could come to depend on it.
- **Reproducing a saved portfolio:** the file would be stored in S3 only when the portfolio is saved, with the hash as the key. That would be at most 10 million files, about 1.3 TB.

## Technologies and deployment

Everything runs in one AWS region, on managed services so that no servers are operated by hand. It starts from what already exists in Question 1: the Docker image and the GitHub Actions pipeline.

| Layer | Technology | Why |
| --- | --- | --- |
| Packaging | Docker | The same image runs the same way on a development machine, in tests and in production. Already exists |
| API | FastAPI with Python, NumPy, pandas and SciPy | The code from Question 1, with no changes to the model |
| Container runtime | Amazon ECS with Fargate | Runs and scales containers without managing servers or a Kubernetes cluster |
| Load balancing and HTTPS | Application Load Balancer | Distributes across replicas and zones, and checks `/health` |
| Traffic protection | Fintual's existing mechanisms | Rate limits are applied in front of the API. If Fintual already has an authenticated gateway that provides them, that one is used before adding infrastructure |
| Database | Amazon RDS for PostgreSQL, Multi-AZ | Backups, patching and automatic failover to the standby |
| Audit | CloudWatch Logs and Amazon S3 | Containers send the events to the log service; records are archived in S3 to keep them for years at low cost |
| Monitoring and alerts | CloudWatch | Metrics for requests, latency, errors and CPU usage, with alarms |
| Integration and deployment | GitHub Actions | The current pipeline; only the final step changes |
| Infrastructure | Terraform | The infrastructure is written down and versioned, and can be recreated |

The Question 1 deployment targets a single Lightsail instance with Caddy in front. That instance and Caddy are replaced by the load balancer and ECS; everything else is added.

### How it is deployed

1. A change lands on the `main` branch.
2. GitHub Actions runs the linter, the type check and the tests, builds the image and verifies that it starts. This step already exists.
3. The image is published to the registry, tagged with the commit identifier.
4. If there are database changes, they are applied as a separate step and are compatible with the previous version of the API.
5. ECS starts replicas with the new image. Each one receives traffic only after it answers `/health`.
6. The previous replicas are removed once the new ones are serving. The deploy is designed to keep the service available.
7. If the new ones do not pass `/health`, ECS rolls back to the previous version on its own.

To roll back manually, the image from an earlier commit is deployed again; it is still in the registry.

### What is monitored

| Signal | Alert when |
| --- | --- |
| Availability | `/health` stops responding from outside |
| Errors | The share of 500 responses goes up |
| Latency | p95 latency stays above 300 ms for a sustained period |
| Capacity | Replicas reach the autoscaling maximum |
| Database | Low disk space, connections at the limit or a failover to the standby |
| Audit | Logged lines do not match optimizations served |
