#!/usr/bin/env python3

import argparse
import csv
import json
from pathlib import Path

from azure.kusto.data import KustoClient, KustoConnectionStringBuilder


CLUSTER = "https://gh-analytics.eastus.kusto.windows.net"
DATABASE = "hydro"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a read-only query against Hydro.")
    parser.add_argument(
        "--query",
        default=(
            '.show tables | where TableName startswith "copilot_cli" '
            'or TableName contains "restricted" | project TableName, DatabaseName'
        ),
        help="KQL query to run (defaults to listing visible Copilot CLI tables).",
    )
    parser.add_argument("--output", type=Path, help="Optional output file path.")
    parser.add_argument(
        "--format",
        choices=("csv", "jsonl"),
        default="jsonl",
        help="Output format when --output is provided (default: jsonl).",
    )
    args = parser.parse_args()

    kcsb = KustoConnectionStringBuilder.with_aad_device_authentication(CLUSTER)
    client = KustoClient(kcsb)
    response = client.execute(DATABASE, args.query)

    table = response.primary_results[0]
    columns = [column.column_name for column in table.columns]
    rows = [dict(zip(columns, row)) for row in table]

    print("\t".join(columns))
    for row in rows:
        print("\t".join(str(row[column]) for column in columns))

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.format == "csv":
            with args.output.open("w", newline="", encoding="utf-8") as output_file:
                writer = csv.DictWriter(output_file, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
        else:
            with args.output.open("w", encoding="utf-8") as output_file:
                for row in rows:
                    output_file.write(json.dumps(row, default=str) + "\n")
        print(f"Wrote {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()