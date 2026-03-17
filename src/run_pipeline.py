from __future__ import annotations

import csv
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean


BASE_DIR = Path(__file__).resolve().parents[1]
RAW_FILE = BASE_DIR / "data" / "raw" / "transport_fares_sample.csv"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORTS_DIR = BASE_DIR / "reports"
DB_FILE = PROCESSED_DIR / "fare_analytics.db"


def parse_float(value: str) -> float | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_int(value: str) -> int | None:
    parsed = parse_float(value)
    if parsed is None:
        return None
    return int(parsed)


def time_band(hour: int) -> str:
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 22:
        return "Evening"
    return "Night"


def load_raw_rows() -> list[dict[str, str]]:
    with RAW_FILE.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def clean_rows(rows: list[dict[str, str]]) -> tuple[list[dict[str, object]], list[dict[str, str]]]:
    cleaned: list[dict[str, object]] = []
    rejected: list[dict[str, str]] = []

    for row in rows:
        status = (row.get("status") or "").strip().lower()
        fare = parse_int(row.get("fare_ngn", ""))
        distance = parse_float(row.get("distance_km", ""))
        duration = parse_int(row.get("duration_min", ""))

        if status != "completed":
            row["rejection_reason"] = "non-completed trip"
            rejected.append(row)
            continue

        if fare is None or distance is None or duration is None:
            row["rejection_reason"] = "missing numeric field"
            rejected.append(row)
            continue

        if fare <= 0 or not 0.5 <= distance <= 60 or not 2 <= duration <= 180:
            row["rejection_reason"] = "out-of-range value"
            rejected.append(row)
            continue

        trip_dt = datetime.strptime(f"{row['date']} {row['trip_time']}", "%Y-%m-%d %H:%M")
        cleaned.append(
            {
                "trip_id": row["trip_id"].strip(),
                "date": row["date"].strip(),
                "trip_time": row["trip_time"].strip(),
                "hour": trip_dt.hour,
                "time_band": time_band(trip_dt.hour),
                "origin": row["origin"].strip(),
                "destination": row["destination"].strip(),
                "distance_km": round(distance, 2),
                "duration_min": duration,
                "fare_ngn": fare,
                "payment_type": row["payment_type"].strip().lower(),
                "status": status,
            }
        )

    return cleaned, rejected


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_route_summary(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: defaultdict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["origin"]), str(row["destination"]))].append(row)

    summary: list[dict[str, object]] = []
    for (origin, destination), items in sorted(grouped.items()):
        summary.append(
            {
                "origin": origin,
                "destination": destination,
                "trip_count": len(items),
                "avg_fare_ngn": round(mean(int(item["fare_ngn"]) for item in items), 2),
                "avg_distance_km": round(mean(float(item["distance_km"]) for item in items), 2),
                "avg_duration_min": round(mean(int(item["duration_min"]) for item in items), 2),
            }
        )
    return summary


def build_hourly_summary(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: defaultdict[int, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[int(row["hour"])].append(row)

    summary: list[dict[str, object]] = []
    for hour in sorted(grouped):
        items = grouped[hour]
        summary.append(
            {
                "hour": hour,
                "trip_count": len(items),
                "avg_fare_ngn": round(mean(int(item["fare_ngn"]) for item in items), 2),
                "avg_duration_min": round(mean(int(item["duration_min"]) for item in items), 2),
            }
        )
    return summary


def write_database(rows: list[dict[str, object]]) -> None:
    connection = sqlite3.connect(DB_FILE)
    try:
        cursor = connection.cursor()
        cursor.execute("DROP TABLE IF EXISTS fares")
        cursor.execute(
            """
            CREATE TABLE fares (
                trip_id TEXT PRIMARY KEY,
                date TEXT,
                trip_time TEXT,
                hour INTEGER,
                time_band TEXT,
                origin TEXT,
                destination TEXT,
                distance_km REAL,
                duration_min INTEGER,
                fare_ngn INTEGER,
                payment_type TEXT,
                status TEXT
            )
            """
        )
        cursor.executemany(
            """
            INSERT INTO fares (
                trip_id, date, trip_time, hour, time_band, origin, destination,
                distance_km, duration_min, fare_ngn, payment_type, status
            ) VALUES (
                :trip_id, :date, :trip_time, :hour, :time_band, :origin, :destination,
                :distance_km, :duration_min, :fare_ngn, :payment_type, :status
            )
            """,
            rows,
        )
        connection.commit()
    finally:
        connection.close()


def top_route(route_summary: list[dict[str, object]]) -> str:
    best = max(route_summary, key=lambda row: int(row["trip_count"]))
    return f"{best['origin']} to {best['destination']} ({best['trip_count']} trips)"


def peak_hour(hourly_summary: list[dict[str, object]]) -> str:
    best = max(hourly_summary, key=lambda row: int(row["trip_count"]))
    return f"{int(best['hour']):02d}:00 ({best['trip_count']} trips)"


def payment_mix(rows: list[dict[str, object]]) -> str:
    counts = Counter(str(row["payment_type"]) for row in rows)
    return ", ".join(f"{key}: {value}" for key, value in sorted(counts.items()))


def write_report(
    raw_count: int,
    cleaned_rows: list[dict[str, object]],
    rejected_rows: list[dict[str, str]],
    route_summary: list[dict[str, object]],
    hourly_summary: list[dict[str, object]],
) -> None:
    avg_fare = round(mean(int(row["fare_ngn"]) for row in cleaned_rows), 2)
    avg_duration = round(mean(int(row["duration_min"]) for row in cleaned_rows), 2)

    markdown = f"""# Transport Fare Analytics Report

## Overview
- Raw records: {raw_count}
- Cleaned records: {len(cleaned_rows)}
- Rejected records: {len(rejected_rows)}
- Average fare: NGN {avg_fare}
- Average duration: {avg_duration} minutes
- Most frequent route: {top_route(route_summary)}
- Peak recorded hour: {peak_hour(hourly_summary)}
- Payment mix: {payment_mix(cleaned_rows)}

## Cleaning Rules
- Removed cancelled trips.
- Removed records with missing fare, distance, or duration values.
- Removed records with invalid fare or duration values.

## Output Files
- `data/processed/cleaned_fares.csv`
- `data/processed/route_summary.csv`
- `data/processed/hourly_summary.csv`
- `data/processed/fare_analytics.db`
"""
    (REPORTS_DIR / "report.md").write_text(markdown, encoding="utf-8")

    route_rows = "\n".join(
        f"<tr><td>{row['origin']}</td><td>{row['destination']}</td><td>{row['trip_count']}</td><td>{row['avg_fare_ngn']}</td></tr>"
        for row in route_summary
    )
    hourly_rows = "\n".join(
        f"<tr><td>{row['hour']:02d}:00</td><td>{row['trip_count']}</td><td>{row['avg_fare_ngn']}</td></tr>"
        for row in hourly_summary
    )
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Transport Fare Analytics Preview</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 40px; color: #1f2937; }}
    h1, h2 {{ margin-bottom: 0.4rem; }}
    .metrics {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin: 24px 0; }}
    .card {{ border: 1px solid #d1d5db; border-radius: 8px; padding: 16px; background: #f9fafb; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
    th, td {{ border: 1px solid #e5e7eb; padding: 10px; text-align: left; }}
    th {{ background: #f3f4f6; }}
  </style>
</head>
<body>
  <h1>Transport Fare Analytics Preview</h1>
  <p>Python workflow for processing and summarizing intra-city transport fare records.</p>
  <div class="metrics">
    <div class="card"><strong>Raw Records</strong><br>{raw_count}</div>
    <div class="card"><strong>Cleaned Records</strong><br>{len(cleaned_rows)}</div>
    <div class="card"><strong>Rejected Records</strong><br>{len(rejected_rows)}</div>
    <div class="card"><strong>Average Fare</strong><br>NGN {avg_fare}</div>
  </div>
  <h2>Route Summary</h2>
  <table>
    <thead><tr><th>Origin</th><th>Destination</th><th>Trips</th><th>Average Fare (NGN)</th></tr></thead>
    <tbody>{route_rows}</tbody>
  </table>
  <h2>Hourly Summary</h2>
  <table>
    <thead><tr><th>Hour</th><th>Trips</th><th>Average Fare (NGN)</th></tr></thead>
    <tbody>{hourly_rows}</tbody>
  </table>
</body>
</html>
"""
    (REPORTS_DIR / "preview.html").write_text(html, encoding="utf-8")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    raw_rows = load_raw_rows()
    cleaned_rows, rejected_rows = clean_rows(raw_rows)
    route_summary = build_route_summary(cleaned_rows)
    hourly_summary = build_hourly_summary(cleaned_rows)

    write_csv(
        PROCESSED_DIR / "cleaned_fares.csv",
        cleaned_rows,
        [
            "trip_id",
            "date",
            "trip_time",
            "hour",
            "time_band",
            "origin",
            "destination",
            "distance_km",
            "duration_min",
            "fare_ngn",
            "payment_type",
            "status",
        ],
    )
    write_csv(
        PROCESSED_DIR / "rejected_rows.csv",
        rejected_rows,
        list(rejected_rows[0].keys()) if rejected_rows else [],
    )
    write_csv(
        PROCESSED_DIR / "route_summary.csv",
        route_summary,
        ["origin", "destination", "trip_count", "avg_fare_ngn", "avg_distance_km", "avg_duration_min"],
    )
    write_csv(
        PROCESSED_DIR / "hourly_summary.csv",
        hourly_summary,
        ["hour", "trip_count", "avg_fare_ngn", "avg_duration_min"],
    )
    write_database(cleaned_rows)
    write_report(len(raw_rows), cleaned_rows, rejected_rows, route_summary, hourly_summary)

    print(f"Processed {len(cleaned_rows)} clean rows and rejected {len(rejected_rows)} rows.")
    print(f"Preview: {REPORTS_DIR / 'preview.html'}")


if __name__ == "__main__":
    main()
