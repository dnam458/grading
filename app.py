from pathlib import Path
import sqlite3

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "scr.csv"
DB_PATH = BASE_DIR / "stat2030.db"
TABLE_NAME = "grades"
REQUIRED_COLUMNS = ["sid", "name", "dept", "mid", "fin", "absent", "hw"]
DISPLAY_COLUMNS = ["sid", "name", "mid", "fin", "att", "hw", "total", "rank", "grade"]


def attendance_score(absent):
    """결석 횟수를 출석점수(10점 만점)로 변환한다."""
    absent = int(absent)
    if absent <= 1:
        return 10
    if absent <= 3:
        return 8
    if absent <= 5:
        return 6
    return 0


def load_source(path=DATA_PATH):
    """CSV 또는 Excel 파일을 읽고 학번을 문자열로 보존한다."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, dtype={"sid": "string"}, encoding="utf-8-sig")
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, dtype={"sid": "string"})
    raise ValueError("지원 형식은 CSV, XLSX, XLSM, XLS입니다.")


def calculate_grades(source):
    """점수·순위·등급을 계산한다. 동점자는 학번순으로 고유 순위를 부여한다."""
    missing = sorted(set(REQUIRED_COLUMNS) - set(source.columns))
    if missing:
        raise ValueError(f"필수 컬럼이 없습니다: {', '.join(missing)}")

    df = source[REQUIRED_COLUMNS].copy()
    df["sid"] = df["sid"].astype("string").str.strip()
    df["name"] = df["name"].astype("string").str.strip()
    df["dept"] = df["dept"].astype("string").str.strip()
    for column in ["mid", "fin", "absent", "hw"]:
        df[column] = pd.to_numeric(df[column], errors="raise")
        if df[column].isna().any():
            raise ValueError(f"{column} 컬럼에 빈 값이 있습니다.")
    if df[["sid", "name"]].isna().any().any() or (df["sid"] == "").any() or (df["name"] == "").any():
        raise ValueError("학번(sid)과 이름(name)은 비어 있을 수 없습니다.")
    if df["sid"].duplicated().any():
        duplicates = df.loc[df["sid"].duplicated(), "sid"].tolist()
        raise ValueError(f"중복 학번이 있습니다: {duplicates}")
    if (df["mid"].lt(0) | df["mid"].gt(40)).any():
        raise ValueError("중간(mid)은 0~40 범위여야 합니다.")
    if (df["fin"].lt(0) | df["fin"].gt(40)).any():
        raise ValueError("기말(fin)은 0~40 범위여야 합니다.")
    if (df["hw"].lt(0) | df["hw"].gt(10)).any():
        raise ValueError("과제(hw)는 0~10 범위여야 합니다.")
    if (df["absent"].lt(0) | (df["absent"] % 1 != 0)).any():
        raise ValueError("결석(absent)은 0 이상의 정수여야 합니다.")

    if df.empty:
        df["att"] = pd.Series(dtype="int64")
        df["total"] = pd.Series(dtype="float64")
        df["rank"] = pd.Series(dtype="int64")
        df["grade"] = pd.Series(dtype="object")
        return df

    df["att"] = df["absent"].map(attendance_score)
    df["total"] = df["mid"] + df["fin"] + df["att"] + df["hw"]
    df = df.sort_values(["total", "sid"], ascending=[False, True], kind="mergesort").reset_index(drop=True)
    df["rank"] = range(1, len(df) + 1)

    n = len(df)
    percentile = df["rank"] / n
    df["grade"] = "F"
    df.loc[percentile <= 0.95, "grade"] = "C"
    df.loc[percentile <= 0.70, "grade"] = "B"
    df.loc[percentile <= 0.30, "grade"] = "A"
    df.loc[(df["att"] == 0) | (df["hw"] == 0), "grade"] = "F"
    return df


def initialize_database(db_path=DB_PATH):
    """DB/테이블을 만들고 입력 파일이 있으면 계산 결과로 갱신한다."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS grades (
                sid TEXT PRIMARY KEY, name TEXT NOT NULL, dept TEXT,
                mid REAL NOT NULL, fin REAL NOT NULL, absent INTEGER NOT NULL,
                hw REAL NOT NULL, att INTEGER NOT NULL, total REAL NOT NULL,
                rank INTEGER NOT NULL, grade TEXT NOT NULL
            )"""
        )
        if DATA_PATH.exists():
            calculated = calculate_grades(load_source(DATA_PATH))
            calculated.to_sql(TABLE_NAME, connection, if_exists="replace", index=False)
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_grades_sid ON grades(sid)")
            connection.commit()
        else:
            connection.commit()


def read_grades(db_path=DB_PATH):
    initialize_database(db_path)
    with sqlite3.connect(db_path) as connection:
        return pd.read_sql_query(
            f"SELECT {', '.join(DISPLAY_COLUMNS)} FROM {TABLE_NAME} ORDER BY rank", connection
        )


def encouragement(grade):
    messages = {
        "A": "뛰어난 성과예요! 꾸준히 노력한 결과를 마음껏 칭찬하고, 다음 목표에도 자신 있게 도전해요.",
        "B": "좋은 결과를 만들었어요. 지금의 페이스를 이어가면 더 큰 성장도 충분히 가능해요!",
        "C": "한 학기 동안 수고 많았어요. 이번 결과를 바탕으로 조금씩 보완하면 다음엔 더 좋아질 거예요.",
        "F": "결과가 아쉽더라도 여러분의 가능성이 정해지는 건 아니에요. 충분히 쉬고, 작은 목표부터 다시 시작해 봐요. 응원할게요!",
    }
    return messages.get(grade, "앞으로의 도전을 응원합니다.")


def reset_search():
    st.session_state.lookup_done = False
    st.session_state.lookup_sid = ""
    st.session_state.lookup_name = ""


def main():
    st.set_page_config(page_title="STAT2030 성적 조회", page_icon="📘", layout="wide")
    st.title("STAT2030 성적 조회")

    try:
        df = read_grades()
    except FileNotFoundError:
        st.error(f"성적 파일을 찾을 수 없습니다: {DATA_PATH}\nCSV 또는 Excel 파일을 data/ 폴더에 넣어 주세요.")
        return
    except (ValueError, pd.errors.ParserError, sqlite3.Error) as exc:
        st.error(f"데이터를 준비하는 중 오류가 발생했습니다: {exc}")
        return

    if df.empty:
        st.info(f"아직 등록된 성적이 없습니다. {DATA_PATH} 에 데이터를 추가하면 DB가 자동 갱신됩니다.")

    st.subheader("전체 성적 대시보드")
    left, right = st.columns(2)
    with left:
        st.caption("등급별 학생 수")
        grade_counts = df["grade"].value_counts().reindex(["A", "B", "C", "F"], fill_value=0)
        st.bar_chart(grade_counts)
    with right:
        st.caption("총점 분포")
        if df.empty:
            st.info("표시할 점수가 없습니다.")
        else:
            histogram = pd.cut(df["total"], bins=10, include_lowest=True).value_counts(sort=False)
            histogram.index = histogram.index.astype(str)
            st.bar_chart(histogram)

    if st.session_state.get("lookup_done", False):
        row = df[(df["sid"].astype(str) == st.session_state.lookup_sid) &
                 (df["name"].astype(str).str.strip() == st.session_state.lookup_name.strip())]
        if row.empty:
            st.warning("입력한 학번과 이름에 해당하는 학생을 찾을 수 없습니다. 다시 확인해 주세요.")
        else:
            student = row.iloc[0]
            st.subheader("개별 성적")
            labels = {"sid": "학번", "name": "이름", "mid": "중간", "fin": "기말", "att": "출석", "hw": "과제", "total": "총점", "rank": "순위", "grade": "등급"}
            details = pd.DataFrame([{"항목": labels[col], "점수/정보": student[col]} for col in DISPLAY_COLUMNS])
            st.dataframe(details, hide_index=True, use_container_width=True)
            st.info(encouragement(student["grade"]))
        st.button("조회 완료", on_click=reset_search, use_container_width=True)
    else:
        st.subheader("학생 성적 조회")
        with st.form("student_lookup"):
            sid = st.text_input("학번", key="sid_input")
            name = st.text_input("이름", key="name_input")
            submitted = st.form_submit_button("조회", use_container_width=True)
        if submitted:
            st.session_state.lookup_sid = sid.strip()
            st.session_state.lookup_name = name.strip()
            st.session_state.lookup_done = True
            st.rerun()


if __name__ == "__main__":
    main()
