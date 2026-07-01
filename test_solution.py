from __future__ import annotations

import pandas as pd
import pytest

from generate_random_report import generate_random_dataframe, run_random_sort_report
from solution import (
    build_group_id,
    build_sort_kind_report,
    iter_datetime_chunks,
    save_sort_kind_report,
)


def make_example_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "dt": pd.to_datetime(
                [
                    "2023-01-01 00:00:01",
                    "2023-01-01 00:00:01",
                    "2023-01-01 00:00:02",
                    "2023-01-01 00:00:02",
                    "2023-01-01 00:00:02",
                    "2023-01-01 00:00:03",
                ]
            ),
            "value": [1, 2, 3, 4, 5, 6],
        }
    )


@pytest.mark.parametrize(
    ("chunk_size", "expected_lengths"),
    [
        (1, [2, 3, 1]),
        (2, [2, 3, 1]),
        (3, [5, 1]),
        (4, [5, 1]),
        (5, [5, 1]),
        (6, [6]),
    ],
)
def test_iter_datetime_chunks_keeps_equal_datetimes_together(
    chunk_size: int,
    expected_lengths: list[int],
) -> None:
    df = make_example_df()

    chunks = list(iter_datetime_chunks(df, by="dt", chunk_size=chunk_size))

    assert [len(chunk) for chunk in chunks] == expected_lengths
    pd.testing.assert_frame_equal(pd.concat(chunks), df)


def test_sort_kind_is_passed_to_sort_values(monkeypatch: pytest.MonkeyPatch) -> None:
    df = pd.DataFrame(
        {
            "dt": pd.to_datetime(
                [
                    "2023-01-01 00:00:02",
                    "2023-01-01 00:00:01",
                    "2023-01-01 00:00:02",
                ]
            ),
            "value": [20, 10, 21],
        }
    )
    original_sort_values = pd.DataFrame.sort_values
    used_kinds = []

    def sort_values_spy(self: pd.DataFrame, *args, **kwargs) -> pd.DataFrame:
        used_kinds.append(kwargs["kind"])
        return original_sort_values(self, *args, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "sort_values", sort_values_spy)

    chunks = list(
        iter_datetime_chunks(
            df,
            by="dt",
            chunk_size=2,
            sort_if_needed=True,
            sort_kind="stable",
        )
    )

    assert used_kinds == ["stable"]
    assert [chunk["value"].tolist() for chunk in chunks] == [[10, 20, 21]]


def test_unsorted_dataframe_raises_without_sort_if_needed() -> None:
    df = pd.DataFrame(
        {
            "dt": pd.to_datetime(
                [
                    "2023-01-01 00:00:02",
                    "2023-01-01 00:00:01",
                    "2023-01-01 00:00:03",
                ]
            )
        }
    )

    with pytest.raises(ValueError, match="sorted"):
        list(iter_datetime_chunks(df, by="dt", chunk_size=2))


def test_missing_datetimes_are_kept_in_one_group_after_sorting() -> None:
    df = pd.DataFrame(
        {
            "dt": pd.to_datetime(
                [
                    "2023-01-01 00:00:02",
                    None,
                    "2023-01-01 00:00:01",
                    None,
                    None,
                ]
            ),
            "value": [20, 100, 10, 101, 102],
        }
    )

    chunks = list(
        iter_datetime_chunks(
            df,
            by="dt",
            chunk_size=2,
            sort_if_needed=True,
            sort_kind="stable",
        )
    )

    assert [len(chunk) for chunk in chunks] == [2, 3]
    assert chunks[-1]["dt"].isna().all()
    assert chunks[-1]["value"].tolist() == [100, 101, 102]


def test_build_group_id_treats_neighboring_missing_values_as_one_group() -> None:
    series = pd.Series(pd.to_datetime(["2023-01-01", None, None]))

    group_id = build_group_id(series)

    assert group_id.tolist() == [1, 2, 2]


def test_build_sort_kind_report_adds_sort_kind_and_chunk_id() -> None:
    df = make_example_df().sample(frac=1, random_state=42)

    report = build_sort_kind_report(
        df,
        by="dt",
        chunk_size=3,
        sort_kinds=("mergesort", "stable"),
    )

    assert report["sort_kind"].unique().tolist() == ["mergesort", "stable"]
    assert set(report["chunk_id"]) == {0, 1}
    assert len(report) == len(df) * 2


def test_save_sort_kind_report_writes_csv(tmp_path) -> None:
    output_path = tmp_path / "sort_kind_report.csv"

    report = save_sort_kind_report(
        make_example_df(),
        by="dt",
        chunk_size=3,
        output_path=output_path,
        sort_kinds=("mergesort", "stable"),
    )
    saved = pd.read_csv(output_path)

    assert output_path.exists()
    assert len(saved) == len(report)
    assert {"source_index", "sort_kind", "chunk_id", "dt", "value"} <= set(
        saved.columns
    )


def test_generate_random_dataframe_is_reproducible() -> None:
    first = generate_random_dataframe(
        row_count=10,
        unique_datetimes=3,
        null_probability=0.5,
        seed=42,
    )
    second = generate_random_dataframe(
        row_count=10,
        unique_datetimes=3,
        null_probability=0.5,
        seed=42,
    )

    pd.testing.assert_frame_equal(first, second)
    assert set(first.columns) == {"source_row", "dt", "value"}


def test_generate_random_dataframe_can_force_missing_datetimes() -> None:
    df = generate_random_dataframe(
        row_count=5,
        unique_datetimes=3,
        null_probability=1,
        seed=42,
    )

    assert df["dt"].isna().all()


def test_run_random_sort_report_writes_all_outputs(tmp_path) -> None:
    result = run_random_sort_report(
        output_dir=tmp_path,
        row_count=12,
        unique_datetimes=4,
        null_probability=0.5,
        min_chunk_size=2,
        max_chunk_size=5,
        seed=42,
        sort_kinds=("mergesort", "stable"),
    )

    input_df = pd.read_csv(result["input_csv_path"])
    report = pd.read_csv(result["report_csv_path"])

    assert result["metadata_path"].exists()
    assert len(input_df) == 12
    assert len(report) == 24
    assert report["sort_kind"].unique().tolist() == ["mergesort", "stable"]
