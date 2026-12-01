import pandas as pd

from app import calculate_grades, attendance_score, load_source


def test_attendance_score_uses_absence_bands():
    assert [attendance_score(x) for x in [0, 1, 2, 3, 4, 5, 6, 20]] == [10, 10, 8, 8, 6, 6, 0, 0]


def test_grades_assign_rank_cutoffs_and_mandatory_f_exceptions():
    df = pd.DataFrame({
        "sid": ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"],
        "name": [f"학생{i}" for i in range(10)],
        "dept": ["교육학과"] * 10,
        "mid": [40, 36, 32, 28, 24, 20, 16, 12, 8, 4],
        "fin": [40, 36, 32, 28, 24, 20, 16, 12, 8, 4],
        "absent": [0] * 10,
        "hw": [10] * 10,
    })
    df.loc[df.sid == "03", "absent"] = 6
    df.loc[df.sid == "04", "hw"] = 0

    result = calculate_grades(df).set_index("sid")

    assert result.loc["01", ["att", "total", "rank", "grade"]].tolist() == [10, 100, 1, "A"]
    assert result.loc["02", "rank"] == 2
    assert result.loc["03", "grade"] == "F"
    assert result.loc["04", "grade"] == "F"
    assert result.loc["05", "grade"] == "B"
    assert result.loc["08", "grade"] == "C"
    assert result.loc["10", "grade"] == "F"


def test_ties_get_stable_unique_ranks_and_empty_data_is_supported():
    source = pd.DataFrame({
        "sid": ["b", "a"], "name": ["B", "A"], "dept": ["D", "D"],
        "mid": [20, 20], "fin": [20, 20], "absent": [0, 0], "hw": [5, 5],
    })
    result = calculate_grades(source)
    assert result.set_index("sid")["rank"].to_dict() == {"a": 1, "b": 2}
    assert calculate_grades(pd.DataFrame(columns=["sid", "name", "dept", "mid", "fin", "absent", "hw"])).empty


def test_load_source_reads_csv_and_excel(tmp_path):
    source = pd.DataFrame({
        "sid": ["001"], "name": ["홍길동"], "dept": ["D"],
        "mid": [10], "fin": [20], "absent": [1], "hw": [5],
    })
    csv_path = tmp_path / "scr.csv"
    xlsx_path = tmp_path / "scr.xlsx"
    source.to_csv(csv_path, index=False)
    source.to_excel(xlsx_path, index=False)
    assert load_source(csv_path).loc[0, "sid"] == "001"
    assert load_source(xlsx_path).loc[0, "name"] == "홍길동"
