#!/usr/bin/env python3
"""Check the observed cadence and continuity of one unfiltered recording."""
import argparse
import csv
import json
import math
from pathlib import Path


def audit(folder: Path) -> dict:
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    rate = meta.get("nominal_sps")
    issues = []
    if not meta.get("closed") or meta.get("error"):
        issues.append("recording not successfully closed")
    if not rate:
        issues.append("unknown nominal sample rate")
    if "printing" not in meta["modes"] and meta.get("capture_scope") != "manual":
        issues.append("filtered job, not a full stream")
    for key in ("queue_dropped_rows", "lost_messages", "driver_flagged_batches",
                "invalid_rows", "missing_adc", "nonmonotonic", "gap_count"):
        if meta.get(key):
            issues.append(key)
    first = previous = None
    n = gaps = backwards = missing = 0
    largest = 0.
    with (folder / "force.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            t = float(row["time_s"])
            if not math.isfinite(t) or not math.isfinite(float(row["force_g"])):
                raise ValueError("non-finite timestamp or force")
            if not row["adc_counts"]:
                missing += 1
            if previous is not None:
                dt = t - previous
                largest = max(largest, dt)
                if dt <= 0:
                    backwards += 1
                elif rate and dt > 1.5 / rate:
                    gaps += 1
            else:
                first = t
            previous = t
            n += 1
    span = previous - first if first is not None and previous is not None else 0.
    measured = (n - 1) / span if span > 0 else None
    if n < 2 or n != meta["written_rows"] or n != meta["received_rows"]:
        issues.append("empty, filtered or inconsistent row count")
    if gaps or backwards or missing:
        issues.append("CSV has gaps, non-increasing timestamps or absent ADC counts")
    if measured and rate and abs(measured / rate - 1) > .01:
        issues.append("observed rate differs from nominal by more than 1%")
    return dict(rows=n, span_s=span, observed_hz=measured, nominal_sps=rate,
                max_gap_s=largest, gaps=gaps, nonmonotonic=backwards,
                missing_adc=missing, nonfresh_rows=meta.get("nonfresh_rows"), issues=issues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.folder)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["issues"])))
