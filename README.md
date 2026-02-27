# MetaStackerBandit — T0 Technical Assessment

Minimal MLOps batch job that reads OHLCV data, computes a rolling mean on the
`close` column, generates binary trading signals, and writes structured metrics
and logs.

## Project Structure

```
├── run.py              # main pipeline script
├── config.yaml         # seed / window / version
├── data.csv            # 10 000-row OHLCV dataset (provided)
├── requirements.txt    # pinned Python dependencies
├── Dockerfile          # containerised runner
├── metrics.json        # sample output from a successful run
├── run.log             # sample log from a successful run
└── README.md
```

## Local Setup

```bash
python -m venv mvenv
mvenv\Scripts\activate        # Windows
# source mvenv/bin/activate   # Linux / macOS

pip install -r requirements.txt
```

## Running Locally

```bash
python run.py --input data.csv --config config.yaml --output metrics.json --log-file run.log
```

All four arguments are required.  No paths are hard-coded in the script.

## Docker

```bash
# build
docker build -t mlops-task .

# run
docker run --rm mlops-task
```

The container copies `data.csv` and `config.yaml` at build time, runs the
pipeline, prints `metrics.json` to stdout, and exits with code 0 on success.

## Configuration (`config.yaml`)

```yaml
seed: 42
window: 5
version: "v1"
```

| Field    | Type   | Purpose                        |
|----------|--------|--------------------------------|
| seed     | int    | NumPy random seed for reproducibility |
| window   | int    | Rolling-mean window size       |
| version  | string | Version tag carried into output |

## Example Output (`metrics.json`)

**Success:**

```json
{
  "version": "v1",
  "rows_processed": 10000,
  "metric": "signal_rate",
  "value": 0.4989,
  "latency_ms": 23,
  "seed": 42,
  "status": "success"
}
```

**Error:**

```json
{
  "version": "v1",
  "status": "error",
  "error_message": "Input file not found: data.csv"
}
```

The metrics JSON is always written, even when the job fails.

## Logging (`run.log`)

The log captures every stage of the pipeline:

1. Job start timestamp
2. Config loaded (seed, window, version)
3. Number of rows ingested
4. Rolling-mean computation
5. Signal generation
6. Metrics summary (signal_rate, rows_processed, latency_ms)
7. Job end status
8. Any validation errors or exceptions

## Signal Logic

- Compute a rolling mean on `close` with the configured `window`.
- For each row: **signal = 1** if `close > rolling_mean`, else **signal = 0**.
- The first `window − 1` rows have no rolling mean yet, so their signal is 0.

## Error Handling

The pipeline validates:

- Missing input file
- Unparseable CSV
- Empty dataset
- Missing `close` column
- Missing / malformed config keys

All failures produce a JSON error output and a non-zero exit code.

## Dependencies

```
numpy==1.26.4
pandas==2.2.1
PyYAML==6.0.1
```
