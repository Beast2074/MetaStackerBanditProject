"""
run.py — Signal generation batch job for MetaStackerBandit.

Reads OHLCV data, computes rolling mean on close, produces
a binary signal column, and writes metrics + logs.
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yaml


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Signal generation pipeline"
    )
    parser.add_argument("--input", required=True,
                        help="Path to input CSV file")
    parser.add_argument("--config", required=True,
                        help="Path to YAML config file")
    parser.add_argument("--output", required=True,
                        help="Path for output metrics JSON")
    parser.add_argument("--log-file", required=True,
                        help="Path for the run log")
    return parser.parse_args()


def setup_logging(log_path):
    logger = logging.getLogger("pipeline")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fh = logging.FileHandler(log_path, mode="w")
    fh.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def load_config(path, logger):
    """Parse YAML config and validate required fields."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path, "r") as f:
        cfg = yaml.safe_load(f)

    if cfg is None:
        raise ValueError("Config file is empty or could not be parsed")

    required = ("seed", "window", "version")
    missing = [k for k in required if k not in cfg]
    if missing:
        raise KeyError(f"Missing config keys: {missing}")

    # basic type checks
    if not isinstance(cfg["seed"], int):
        raise ValueError(f"seed must be an integer, got {type(cfg['seed']).__name__}")
    if not isinstance(cfg["window"], int) or cfg["window"] < 1:
        raise ValueError(f"window must be a positive integer, got {cfg['window']}")
    if not isinstance(cfg["version"], str):
        raise ValueError("version must be a string")

    logger.info("Config loaded — seed=%d, window=%d, version=%s",
                cfg["seed"], cfg["window"], cfg["version"])
    return cfg


def load_data(path, logger):
    """Read CSV and make sure it has a 'close' column."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Input file not found: {path}")

    try:
        df = pd.read_csv(path)
    except pd.errors.ParserError as exc:
        raise ValueError(f"CSV parse error: {exc}")

    if df.empty:
        raise ValueError("Input CSV is empty (zero rows)")

    if "close" not in df.columns:
        raise KeyError("Required column 'close' is missing from the dataset")

    logger.info("Loaded %d rows from %s", len(df), os.path.basename(path))
    return df


def compute_rolling_mean(df, window, logger):
    """Add rolling_mean column based on close prices."""
    df["rolling_mean"] = df["close"].rolling(window=window).mean()
    logger.info("Computed rolling mean (window=%d)", window)
    return df


def generate_signals(df, logger):
    """
    Binary signal: 1 when close > rolling_mean, else 0.
    First (window-1) rows have NaN rolling_mean → signal = 0.
    """
    df["signal"] = 0
    mask = df["rolling_mean"].notna()
    df.loc[mask, "signal"] = (
        df.loc[mask, "close"] > df.loc[mask, "rolling_mean"]
    ).astype(int)

    logger.info("Signal generation complete")
    return df


def build_metrics(df, cfg, elapsed_sec):
    rows = len(df)
    sig_rate = round(float(df["signal"].mean()), 4)
    lat_ms = int(elapsed_sec * 1000)

    return {
        "version": cfg["version"],
        "rows_processed": rows,
        "metric": "signal_rate",
        "value": sig_rate,
        "latency_ms": lat_ms,
        "seed": cfg["seed"],
        "status": "success",
    }


def write_metrics(metrics, path, logger):
    with open(path, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("Metrics written to %s", path)


def write_error_metrics(path, msg, version="v1"):
    """Always write metrics JSON, even on failure."""
    payload = {
        "version": version,
        "status": "error",
        "error_message": str(msg),
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


def main():
    t0 = time.time()
    args = parse_arguments()

    logger = setup_logging(args.log_file)
    logger.info("Job started at %s", datetime.now(timezone.utc).isoformat())

    version = "v1"  # fallback if config fails to load

    try:
        # 1) config
        cfg = load_config(args.config, logger)
        version = cfg["version"]

        # reproducibility
        np.random.seed(cfg["seed"])

        # 2) data
        df = load_data(args.input, logger)

        # 3) rolling mean
        df = compute_rolling_mean(df, cfg["window"], logger)

        # 4) signal
        df = generate_signals(df, logger)

        # 5) metrics
        elapsed = time.time() - t0
        metrics = build_metrics(df, cfg, elapsed)

        logger.info("Metrics summary — rows_processed=%d, signal_rate=%.4f, latency_ms=%d",
                     metrics["rows_processed"], metrics["value"], metrics["latency_ms"])

        write_metrics(metrics, args.output, logger)

        # print to stdout so Docker logs capture it
        print(json.dumps(metrics, indent=2))

        logger.info("Job finished successfully")

    except FileNotFoundError as err:
        logger.error("File error: %s", err)
        write_error_metrics(args.output, err, version)
        sys.exit(1)

    except KeyError as err:
        logger.error("Key error: %s", err)
        write_error_metrics(args.output, str(err).strip("'\""), version)
        sys.exit(1)

    except ValueError as err:
        logger.error("Validation error: %s", err)
        write_error_metrics(args.output, err, version)
        sys.exit(1)

    except Exception as err:
        logger.error("Unexpected error: %s", err)
        write_error_metrics(args.output, err, version)
        sys.exit(1)


if __name__ == "__main__":
    main()
