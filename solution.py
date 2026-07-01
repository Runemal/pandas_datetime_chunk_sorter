from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pandas as pd

DEFAULT_SORT_KINDS = ("quicksort", "mergesort", "heapsort", "stable")


def is_sorted_with_missing_last(series: pd.Series) -> bool:
    """Проверить сортировку, считая пустые значения единым блоком в конце."""
    missing = series.isna()
    non_missing = series[~missing]
    has_non_missing_after_missing = ((~missing) & missing.cumsum().gt(0)).any()

    return bool(
        non_missing.is_monotonic_increasing
        and not has_non_missing_after_missing
    )


def build_group_id(series: pd.Series) -> pd.Series:
    """Построить id групп, считая соседние пустые значения одной группой."""
    previous = series.shift()
    both_missing = series.isna() & previous.isna()
    starts_new_group = series.ne(previous) & ~both_missing
    starts_new_group.iloc[0] = True

    return starts_new_group.cumsum()


def iter_datetime_chunks(
    df: pd.DataFrame,
    by: str | pd.Series,
    chunk_size: int,
    sort_if_needed: bool = False,
    sort_kind: str = "mergesort",
) -> Iterator[pd.DataFrame]:
    """Вернуть чанки dataframe, не разделяя одинаковые datetime между чанками."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")

    series = df[by] if isinstance(by, str) else by
    if len(series) != len(df):
        raise ValueError("by series length must match dataframe length")
    if not series.index.equals(df.index):
        raise ValueError("by series index must match dataframe index")

    if len(df) == 0:
        return

    if not is_sorted_with_missing_last(series):
        if not sort_if_needed:
            raise ValueError("by series must be sorted in ascending order")
        if not isinstance(by, str):
            raise ValueError("sort_if_needed=True requires by to be a column name")
        df = df.sort_values(by, kind=sort_kind)
        series = df[by]

    if len(df) <= chunk_size:
        yield df
        return

    group_id = build_group_id(series)

    group_sizes = group_id.groupby(group_id, sort=False).size()
    rows_before_group = group_sizes.cumsum().shift(fill_value=0)
    chunk_id_by_group = rows_before_group // chunk_size
    chunk_id_by_row = group_id.map(chunk_id_by_group)

    for _, chunk in df.groupby(chunk_id_by_row, sort=False):
        yield chunk


def build_sort_kind_report(
    df: pd.DataFrame,
    by: str,
    chunk_size: int,
    sort_kinds: tuple[str, ...] = DEFAULT_SORT_KINDS,
) -> pd.DataFrame:
    """Собрать dataframe с результатами чанкинга для разных sort_values(kind=...)."""
    reports = []

    for sort_kind in sort_kinds:
        chunks = iter_datetime_chunks(
            df,
            by=by,
            chunk_size=chunk_size,
            sort_if_needed=True,
            sort_kind=sort_kind,
        )

        for chunk_id, chunk in enumerate(chunks):
            # Копия нужна только для отчета: добавляем служебные колонки.
            report_chunk = chunk.copy()
            report_chunk.insert(0, "sort_kind", sort_kind)
            report_chunk.insert(1, "chunk_id", chunk_id)
            reports.append(report_chunk)

    if not reports:
        return pd.DataFrame()

    return pd.concat(reports)


def save_sort_kind_report(
    df: pd.DataFrame,
    by: str,
    chunk_size: int,
    output_path: str | Path,
    sort_kinds: tuple[str, ...] = DEFAULT_SORT_KINDS,
) -> pd.DataFrame:
    """Сохранить сравнение разных sort_values(kind=...) в CSV и вернуть отчет."""
    report = build_sort_kind_report(
        df=df,
        by=by,
        chunk_size=chunk_size,
        sort_kinds=sort_kinds,
    )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(path, index=True, index_label="source_index")
    return report
