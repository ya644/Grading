from __future__ import annotations

import pandas as pd

from app import calculate_scores, load_source_data, load_from_sqlite, save_to_sqlite


def sample_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sid": ["s1", "s2", "s3", "s4"],
            "name": ["가", "나", "다", "라"],
            "dept": ["x"] * 4,
            "mid": [40, 30, 20, 10],
            "fin": [40, 30, 20, 10],
            "absent": [1, 3, 5, 6],
            "hw": [10, 10, 0, 10],
        }
    )


def test_score_calculation_applies_attendance_and_forced_f_grade():
    result = calculate_scores(sample_data())
    assert result["att"].tolist() == [10, 8, 6, 0]
    assert result["total"].tolist() == [100, 78, 46, 30]
    assert result.loc[result.sid == "s3", "grade"].item() == "F"
    assert result.loc[result.sid == "s4", "grade"].item() == "F"
    assert result["rank"].tolist() == [1, 2, 3, 4]


def test_grade_percentile_caps_normal_students_with_ties():
    raw = pd.DataFrame(
        {
            "sid": [f"s{i}" for i in range(1, 11)],
            "name": [f"n{i}" for i in range(1, 11)],
            "dept": ["x"] * 10,
            "mid": [40, 36, 32, 28, 24, 20, 16, 12, 8, 4],
            "fin": [40, 36, 32, 28, 24, 20, 16, 12, 8, 4],
            "absent": [0] * 10,
            "hw": [10] * 10,
        }
    )
    result = calculate_scores(raw)
    assert result.grade.value_counts().to_dict() == {"A": 3, "B": 4, "C": 2, "F": 1}
    assert result.grade.iloc[0] == "A"
    assert result.grade.iloc[-1] == "F"


def test_csv_loader_reads_source_and_requires_expected_columns(tmp_path):
    source = tmp_path / "scr.csv"
    pd.DataFrame(
        {"sid": ["s1"], "name": ["가"], "dept": ["x"], "mid": [20], "fin": [20], "absent": [0], "hw": [10]}
    ).to_csv(source, index=False)
    assert load_source_data(source).loc[0, "name"] == "가"


def test_tied_scores_share_grade_without_exceeding_rank_boundary():
    raw = sample_data().iloc[:3].copy()
    raw.loc[1, ["mid", "fin", "absent", "hw"]] = [40, 40, 1, 10]
    result = calculate_scores(raw)
    assert result.loc[0, "rank"] == result.loc[1, "rank"] == 1
    assert result.loc[0, "grade"] == result.loc[1, "grade"] == "B"


def test_sqlite_round_trip_contains_calculated_columns(tmp_path):
    expected = calculate_scores(sample_data())
    db = tmp_path / "stat2030.db"
    save_to_sqlite(expected, db)
    actual = load_from_sqlite(db)
    assert set(["att", "total", "rank", "grade"]).issubset(actual.columns)
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False)


def test_grade_boundaries_use_integer_quota_when_percent_is_fractional():
    rows = [
        {"sid": f"s{i}", "name": f"n{i}", "dept": "x", "mid": 40 - i, "fin": 40, "absent": 0, "hw": 10}
        for i in range(1, 21)
    ]
    result = calculate_scores(pd.DataFrame(rows))
    assert result.grade.value_counts().to_dict() == {"A": 6, "B": 8, "C": 5, "F": 1}


def test_attendance_score_thresholds():
    raw = pd.DataFrame(
        {
            "sid": [f"s{i}" for i in range(8)],
            "name": [f"n{i}" for i in range(8)],
            "dept": ["x"] * 8,
            "mid": [1] * 8,
            "fin": [1] * 8,
            "absent": [0, 1, 2, 3, 4, 5, 6, 20],
            "hw": [1] * 8,
        }
    )
    assert calculate_scores(raw).att.tolist() == [10, 10, 8, 8, 6, 6, 0, 0]
