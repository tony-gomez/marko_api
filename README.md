# marko_api

A REST API that returns an optimal portfolio from a CSV of daily returns. Built with Python,
FastAPI and SciPy for Fintual's technical challenge.

- **Question 1, the implementation:** this repository, described below.
- **Question 2, the system design:** [docs/system-design.md](docs/system-design.md), summarised
  [at the end](#question-2-system-design).

## Run it

You need [Docker](https://docs.docker.com/get-docker/).

```bash
git clone https://github.com/tony-gomez/marko_api.git
cd marko_api
docker compose up --build
```

The API is now at `http://localhost:8000`, with interactive docs at `http://localhost:8000/docs`.

```bash
curl -X POST http://localhost:8000/optimize-portfolio \
  -H "Content-Type: multipart/form-data" \
  -F "file=@returns.csv" \
  -F "risk_level=0.12" \
  -F "max_weight=0.15"
```

```json
{ "optimal_portfolio": { "SPY US Equity": 0.15, "FTEC US Equity": 0.008067, "...": 0.0 } }
```

### Without Docker

You need [uv](https://docs.astral.sh/uv/).

```bash
make install   # dependencies and git hooks
make dev       # run with hot reload on port 8000
make check     # lint, type check and tests
```

## The endpoint

`POST /optimize-portfolio`, as `multipart/form-data`:

| Field | Meaning |
|---|---|
| `file` | CSV of daily returns: dates in the first column, one column per ticker, the header is the ticker. |
| `risk_level` | Maximum annualised volatility, as a decimal. `0.12` means 12% a year. |
| `max_weight` | Maximum weight per asset, as a decimal. `0.15` means 15%. |

Days where any ticker has no value are dropped, which includes the empty first row such files
usually have.

Errors come back as JSON with the explanation under `detail`:

| Status | When |
|---|---|
| 422 | The file is not a usable returns table, a field is missing or invalid, or no portfolio can satisfy the limits. The message says which, and for impossible limits it gives the minimum that would work. |
| 413 | The file is larger than 5 MB. |

## The model

**Markowitz mean-variance optimisation**, solved with SciPy's SLSQP.

The portfolio returned is the one with the highest expected return such that:

- its annualised volatility is at most `risk_level`
- every weight is between 0 and `max_weight` (no short selling)
- the weights add up to 1 (fully invested)

How it is computed (`app/optimizer.py`):

1. **Estimate.** From the daily returns, take each asset's mean return and the covariance matrix,
   and annualise both by multiplying by 252 trading days.
2. **Find the safest portfolio.** Minimise variance within the weight limits. If even this
   portfolio is more volatile than `risk_level`, the request is impossible and is rejected.
3. **Maximise return.** Starting from that portfolio, maximise expected return with the
   volatility limit added as a constraint.

### Why this model

- The two inputs map directly onto it: `risk_level` is the risk constraint and `max_weight` is
  the bound on each weight. Nothing has to be reinterpreted.
- It accounts for diversification. Risk comes from the covariance matrix, so assets that do not
  move together lower the portfolio's volatility.
- The problem is convex, so the solver finds the best portfolio, and the same input always
  gives the same output.
- It is small and readable: one function, with NumPy, pandas and SciPy as the only dependencies.

Volatility was chosen as the risk metric because it is the one the model is built around and the
one most people can read without explanation.

### Limitations

- **Expected returns are noisy.** The historical mean is a weak forecast, and the optimiser leans
  heavily on it: the assets that did best in the sample are pushed to the weight cap.
- **Volatility treats gains and losses alike**, and says little about rare large losses.
- **No cash.** The portfolio is always fully invested, so a `risk_level` below what the assets
  can reach is rejected rather than met by holding part in cash.
- **One short history shortens all of them.** A day is dropped if any ticker is missing, so a
  recently listed asset reduces the sample for every asset.
- **Daily data is assumed.** Weekly or monthly returns would be annualised incorrectly.
- **Returns are taken as given.** If the file holds price returns without dividends or interest,
  income-paying assets such as bond and T-bill ETFs look worse than they are.

## Left out on purpose

These belong in a production service and were left out to keep the exercise small.

Model:

- A more robust covariance estimate (Ledoit-Wolf shrinkage) and better return forecasts
  (shrinkage towards a prior, or Black-Litterman).
- A tail-risk measure such as CVaR as an alternative to volatility.
- A risk-free asset, transaction costs and turnover limits.

Service:

- A cap on the number of assets and a rate limit. The endpoint is public and unauthenticated, as
  the exercise asks, so a very wide file or a burst of requests can tie up the workers.
- Authentication (API keys) and per-client quotas.
- Structured logs shipped off the server, metrics, uptime checks and alerts. Today there are
  only the server's access logs and a container health check.
- A single error format, and a JSON response if the solver itself fails.
- HTTPS with a domain, more than one instance and zero-downtime deploys. Today it is one
  Lightsail instance behind Caddy, and a deploy restarts the container.

## Project layout

```
app/
  main.py        builds the FastAPI app
  api.py         routes
  parser.py      CSV -> clean table of returns
  optimizer.py   the model
  schemas.py     response models
  config.py      settings (MARKO_* environment variables, all optional)
tests/
deploy/          production Compose file, Caddy config and server scripts
docs/            system design for Question 2
.github/         CI and deploy workflows
```

## Question 2: system design

A proposed architecture for taking the optimiser to production and integrating it with the
Fintual app.

The design favours operational simplicity, availability and horizontal scaling, and reuses the
implementation from Question 1.

It covers:

- 46 optimisations per second on average and 230 at peak.
- A stateless API with multiple replicas.
- PostgreSQL for saved portfolios.
- Auditing, monitoring and fault tolerance.

**[Read the full system design](docs/system-design.md)**

The architecture described there is a production proposal, not the infrastructure implemented in
this repository.
