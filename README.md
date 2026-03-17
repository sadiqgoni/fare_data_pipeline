# Fare Data Pipeline

This project implements a Python workflow for processing urban transport fare records.

It ingests trip data from CSV, validates and cleans the records, stores the processed rows in SQLite, and generates summary outputs for route-level and time-based analysis.

## What It Does

- loads raw trip and fare records from CSV
- removes cancelled trips and invalid values
- derives time-based fields from trip timestamps
- writes cleaned data to CSV and SQLite
- generates route-level and hour-level summary tables
- creates HTML and markdown reports from the processed data

## Sample Results

Using the included sample dataset:

- raw records: 28
- cleaned records: 23
- rejected records: 5
- average fare: NGN 905.22
- average duration: 21.52 minutes
- most frequent route: Sharada to Kurna
- peak recorded hour: 07:00

Example route summary:

| Origin | Destination | Trips | Average Fare (NGN) |
| --- | --- | ---: | ---: |
| Sharada | Kurna | 4 | 1105 |
| Bompai | Sabuwar Kofa | 3 | 710 |
| Hotoro | Fagge | 3 | 920 |
| Tarauni | BUK New Site | 3 | 1210 |

## Project Structure

```text
fare_data_pipeline/
|-- data/
|   |-- raw/transport_fares_sample.csv
|   `-- processed/
|-- reports/
|-- src/run_pipeline.py
`-- README.md
```

## Run It

```bash
python3 src/run_pipeline.py
```

## Generated Outputs

After running the pipeline, check:

- `data/processed/cleaned_fares.csv`
- `data/processed/route_summary.csv`
- `data/processed/hourly_summary.csv`
- `data/processed/fare_analytics.db`
- `reports/report.md`
- `reports/preview.html`

## Dataset Note

The current dataset contains sample intra-city transport fare records based on Kano routes and is intended for demonstration of the data workflow.
