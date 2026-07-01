from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import pandas as pd

from solution import DEFAULT_SORT_KINDS, save_sort_kind_report


DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "generated_reports"


def generate_random_dataframe(
    row_count: int = 40,
    unique_datetimes: int = 8,
    null_probability: float = 0.1,
    seed: int | None = None,
) -> pd.DataFrame:
    """Сгенерировать случайный неотсортированный dataframe с повторяющимися dt."""
    if row_count <= 0:
        raise ValueError("row_count must be a positive integer")
    if unique_datetimes <= 0:
        raise ValueError("unique_datetimes must be a positive integer")
    if not 0 <= null_probability <= 1:
        raise ValueError("null_probability must be between 0 and 1")

    rng = random.Random(seed)
    base_dt = pd.Timestamp("2023-01-01 00:00:00")
    datetime_pool = [
        base_dt + pd.Timedelta(seconds=second)
        for second in range(unique_datetimes)
    ]

    rows = []
    for source_row in range(row_count):
        rows.append(
            {
                "source_row": source_row,
                "dt": (
                    pd.NaT
                    if rng.random() < null_probability
                    else rng.choice(datetime_pool)
                ),
                "value": rng.randint(1000, 9999),
            }
        )

    # Перемешиваем уже готовые строки, чтобы вход почти наверняка был
    # неотсортированным и sort_values(kind=...) реально участвовал в прогоне.
    rng.shuffle(rows)
    return pd.DataFrame(rows)


def choose_random_chunk_size(
    row_count: int,
    min_chunk_size: int = 2,
    max_chunk_size: int | None = None,
    seed: int | None = None,
) -> int:
    """Выбрать случайный размер чанка в заданных границах."""
    if min_chunk_size <= 0:
        raise ValueError("min_chunk_size must be a positive integer")

    upper_bound = max_chunk_size if max_chunk_size is not None else row_count
    if upper_bound < min_chunk_size:
        raise ValueError("max_chunk_size must be greater than or equal to min_chunk_size")

    rng = random.Random(seed)
    return rng.randint(min_chunk_size, upper_bound)


def run_random_sort_report(
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    row_count: int = 40,
    unique_datetimes: int = 8,
    null_probability: float = 0.1,
    min_chunk_size: int = 2,
    max_chunk_size: int | None = None,
    seed: int | None = None,
    sort_kinds: tuple[str, ...] = DEFAULT_SORT_KINDS,
) -> dict[str, Path | int | None]:
    """Сгенерировать dataframe, прогнать чанкинг и сохранить результаты."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    dataframe_seed = seed
    chunk_seed = None if seed is None else seed + 1

    df = generate_random_dataframe(
        row_count=row_count,
        unique_datetimes=unique_datetimes,
        null_probability=null_probability,
        seed=dataframe_seed,
    )
    chunk_size = choose_random_chunk_size(
        row_count=len(df),
        min_chunk_size=min_chunk_size,
        max_chunk_size=max_chunk_size,
        seed=chunk_seed,
    )

    input_csv_path = output_path / "input_dataframe.csv"
    report_csv_path = output_path / "sort_kind_report.csv"
    metadata_path = output_path / "metadata.json"

    df.to_csv(input_csv_path, index=False)
    report = save_sort_kind_report(
        df=df,
        by="dt",
        chunk_size=chunk_size,
        output_path=report_csv_path,
        sort_kinds=sort_kinds,
    )

    metadata = {
        "row_count": row_count,
        "unique_datetimes": unique_datetimes,
        "null_probability": null_probability,
        "chunk_size": chunk_size,
        "seed": seed,
        "sort_kinds": list(sort_kinds),
        "input_csv_path": str(input_csv_path),
        "report_csv_path": str(report_csv_path),
        "report_rows": len(report),
    }
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "chunk_size": chunk_size,
        "seed": seed,
        "input_csv_path": input_csv_path,
        "report_csv_path": report_csv_path,
        "metadata_path": metadata_path,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a random dataframe and save chunking reports.",
    )
    parser.add_argument("--rows", type=int, default=40)
    parser.add_argument("--unique-datetimes", type=int, default=8)
    parser.add_argument("--null-probability", type=float, default=0.1)
    parser.add_argument("--min-chunk-size", type=int, default=2)
    parser.add_argument("--max-chunk-size", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--sort-kinds", nargs="+", default=list(DEFAULT_SORT_KINDS))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_random_sort_report(
        output_dir=args.output_dir,
        row_count=args.rows,
        unique_datetimes=args.unique_datetimes,
        null_probability=args.null_probability,
        min_chunk_size=args.min_chunk_size,
        max_chunk_size=args.max_chunk_size,
        seed=args.seed,
        sort_kinds=tuple(args.sort_kinds),
    )

    print(f"chunk_size: {result['chunk_size']}")
    print(f"input: {result['input_csv_path']}")
    print(f"report: {result['report_csv_path']}")
    print(f"metadata: {result['metadata_path']}")


if __name__ == "__main__":
    main()
