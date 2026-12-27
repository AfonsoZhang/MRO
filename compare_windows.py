"""Paired course experiment. No writes unless --output is supplied."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

INPUT = Path(__file__).with_name("Clean Data 2.xlsx")
WINDOWS = ((80, 90), (90, 100))
DAILY_LIMIT = 20.0
TOL = 1e-9


def bounds(intervals, lower, upper):
    """Inclusive whole-day limits, using integer arithmetic at both endpoints."""
    values = np.asarray(intervals, dtype=float)
    if not (isinstance(lower, int) and isinstance(upper, int) and 0 < lower <= upper <= 100):
        raise ValueError("Window percentages must be integers in 1..100, low to high")
    if (values.ndim != 1 or not values.size or not np.isfinite(values).all()
            or (values <= 0).any() or (values != np.floor(values)).any()
            or (values > np.iinfo(np.int64).max // 101).any()):
        raise ValueError("Expected positive whole-day intervals")
    days = values.astype(np.int64)
    start, end = (days * lower + 99) // 100, days * upper // 100
    if np.any(start > end):
        raise ValueError("Window contains no whole day for at least one task")
    return start, end


def inputs(data):
    if data["ID"].isna().any() or not data["ID"].is_unique:
        raise ValueError("Each task needs a unique ID")
    dates = pd.to_datetime(data["Last"], errors="raise")
    if dates.isna().any() or not dates.eq(dates.dt.normalize()).all() or dates.dt.tz is not None:
        raise ValueError("Last must be a local calendar date at midnight")
    hours = data["EstMH_hours"].to_numpy(dtype=float)
    if not np.isfinite(hours).all() or (hours <= 0).any():
        raise ValueError("Hours must be finite and positive")
    if (hours > DAILY_LIMIT + TOL).any():
        raise ValueError("A single task exceeds daily capacity")
    last = dates.to_numpy(dtype="datetime64[D]").astype(np.int64)
    return last, hours


@njit
def _decode(orders, first, last, history, hours, limit):
    """Assign each job to its latest available day in the proposed order."""
    population, jobs = orders.shape
    scores = np.full(population, np.inf)
    schedules = np.empty_like(orders)
    offset = first.min()
    span = last.max() - offset + 1
    for i in range(population):
        daily = np.zeros(span)
        for j in orders[i]:
            day = last[j]
            while day >= first[j] and daily[day - offset] + hours[j] > limit + TOL:
                day -= 1
            if day < first[j]:
                break
            daily[day - offset] += hours[j]
            schedules[i, j] = day
        else:
            # Compare every individual in task order, independent of the permutation.
            cost = 0.0
            for j in range(jobs):
                cost += hours[j] / (schedules[i, j] - history[j])
            scores[i] = cost
    return scores, schedules


def optimize(data, window, *, seed=2024, population=64, generations=80):
    """Biased random-key GA. Reuse the same workload limit and search budget."""
    if population < 4 or generations < 1:
        raise ValueError("Need at least four individuals and one generation")
    history, hours = inputs(data)
    start, end = bounds(data["interval_days"], *window)
    first, last = history + start, history + end
    rng = np.random.default_rng(seed)
    keys = rng.random((population, len(data)))
    # Reserve early positions for tight windows in part of the population.
    # Uniform random orders alone can block every date of a short job.
    slack = last - first
    relative = slack / max(1, slack.max())
    biased = population // 4
    keys[:biased] = 0.8 * relative + 0.2 * keys[:biased]
    keys[0] = relative
    elite = max(1, population // 5)
    immigrants = max(1, population // 10)
    children = population - elite - immigrants
    for step in range(generations):
        orders = np.argsort(keys, axis=1, kind="stable")
        scores, days = _decode(orders, first, last, history, hours, DAILY_LIMIT)
        rank = np.argsort(scores, kind="stable")
        if step + 1 == generations:
            break
        parents = keys[rank]
        high = parents[rng.integers(0, elite, size=children)]
        rest = parents[rng.integers(elite, population, size=children)]
        keys[:elite] = parents[:elite]
        keys[elite:elite + children] = np.where(rng.random(high.shape) < .7, high, rest)
        keys[-immigrants:] = rng.random((immigrants, len(data)))
    if not np.isfinite(scores[rank[0]]):
        raise ValueError("No feasible schedule found in this search budget")
    table = data[["ID", "Last", "interval_days", "EstMH_hours"]].copy()
    table["Planned"] = days[rank[0]].astype("datetime64[D]")
    return table


def audit(data, plan, window):
    """Check the assigned dates against original IDs and intervals, without the decoder."""
    if not plan["ID"].is_unique or set(data["ID"]) != set(plan["ID"]):
        raise ValueError("Missing, duplicated or unexpected task IDs")
    history, hours = inputs(data)
    planned = pd.to_datetime(plan.set_index("ID")["Planned"].loc[data["ID"]], errors="raise")
    if (planned.isna().any() or not planned.eq(planned.dt.normalize()).all()
            or planned.dt.tz is not None):
        raise ValueError("Expected one whole planned day per task")
    days = planned.to_numpy(dtype="datetime64[D]").astype(np.int64)
    gap = days - history
    interval = data["interval_days"].to_numpy(dtype=float)
    low, high = window
    if not np.all((gap > 0) & (100 * gap >= low * interval) & (100 * gap <= high * interval)):
        raise ValueError("Task outside its interval window")
    loads = pd.Series(hours, index=days).groupby(level=0).sum()
    if loads.max() > DAILY_LIMIT + TOL:
        raise ValueError("Daily workload exceeds capacity")
    return dict(tasks=len(gap), active_days=len(loads), peak_hours=round(float(loads.max()), 6),
                mean_utilization_pct=round(float(np.mean(100 * gap / interval)), 4),
                objective=round(float(np.sum(hours / gap)), 8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=INPUT)
    parser.add_argument("--output", type=Path, help="New directory for CSV schedules and summary")
    parser.add_argument("--seeds", type=int, nargs="+", default=[2024, 2025, 2026])
    args = parser.parse_args()
    if len(set(args.seeds)) != len(args.seeds) or min(args.seeds) < 0:
        parser.error("Use distinct nonnegative seeds")
    data = pd.read_excel(args.data, sheet_name="Sheet1")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    runs = []
    for seed in args.seeds:
        for window in WINDOWS:
            table = optimize(data, window, seed=seed)
            if args.output:
                filename = args.output / f"schedule-{window[0]}-{window[1]}-{seed}.csv"
                table.to_csv(filename, index=False, date_format="%Y-%m-%d")
                table = pd.read_csv(filename)
            runs.append(dict(window=list(window), seed=seed, **audit(data, table, window)))
    report = json.dumps(runs, indent=2, allow_nan=False)
    if args.output:
        (args.output / "summary.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
