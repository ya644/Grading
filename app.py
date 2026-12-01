from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
DEFAULT_SOURCE = DATA_DIR / "scr.csv"
DB_PATH = PROJECT_DIR / "stat2030.db"
REQUIRED_COLUMNS = ["sid", "name", "dept", "mid", "fin", "absent", "hw"]
GRADE_ORDER = ["A", "B", "C", "F"]


def load_source_data(path: str | Path) -> pd.DataFrame:
    """Load CSV or Excel input and verify the required columns."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"입력 데이터 파일을 찾을 수 없습니다: {path}")
    if path.suffix.lower() in {".xlsx", ".xls"}:
        data = pd.read_excel(path)
    else:
        try:
            data = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            data = pd.read_csv(path, encoding="cp949")
    data.columns = data.columns.astype(str).str.strip().str.lower()
    missing = sorted(set(REQUIRED_COLUMNS) - set(data.columns))
    if missing:
        raise ValueError(f"필수 컬럼이 없습니다: {', '.join(missing)}")
    return data[REQUIRED_COLUMNS].copy()


def calculate_scores(raw: pd.DataFrame) -> pd.DataFrame:
    """Compute attendance, total, competition rank, and capped percentile grades."""
    missing = sorted(set(REQUIRED_COLUMNS) - set(raw.columns))
    if missing:
        raise ValueError(f"필수 컬럼이 없습니다: {', '.join(missing)}")
    df = raw[REQUIRED_COLUMNS].copy()
    df["sid"] = df["sid"].astype("string").str.strip()
    df["name"] = df["name"].astype("string").str.strip()
    df["dept"] = df["dept"].astype("string").fillna("").str.strip()
    for col in ["mid", "fin", "absent", "hw"]:
        df[col] = pd.to_numeric(df[col], errors="raise")
        if df[col].isna().any():
            raise ValueError(f"{col} 컬럼에 빈 값이 있습니다.")
    if df[["sid", "name"]].isna().any().any() or (df["sid"] == "").any() or (df["name"] == "").any():
        raise ValueError("학번(sid)과 이름(name)은 비어 있을 수 없습니다.")
    if df["sid"].duplicated().any():
        raise ValueError("학번(sid)은 중복될 수 없습니다.")
    if (df["absent"] < 0).any():
        raise ValueError("결석 횟수(absent)는 음수일 수 없습니다.")
    for col, maximum in [("mid", 40), ("fin", 40), ("hw", 10)]:
        if ((df[col] < 0) | (df[col] > maximum)).any():
            raise ValueError(f"{col} 점수는 0~{maximum} 범위여야 합니다.")

    df["att"] = df["absent"].map(lambda n: 10 if n <= 1 else 8 if n <= 3 else 6 if n <= 5 else 0)
    df["total"] = df["mid"] + df["fin"] + df["att"] + df["hw"]
    df["rank"] = df["total"].rank(method="min", ascending=False).astype(int)

    # Competition ranks make ties share grades without exceeding each quota.
    n = len(df)
    if n:
        rank = df["rank"]
        df["grade"] = "F"
        df.loc[rank <= int(n * 0.95), "grade"] = "C"
        df.loc[rank <= int(n * 0.70), "grade"] = "B"
        df.loc[rank <= int(n * 0.30), "grade"] = "A"
        df.loc[(df["att"] == 0) | (df["hw"] == 0), "grade"] = "F"
    else:
        df["grade"] = pd.Series(dtype="object")
    return df


def save_to_sqlite(data: pd.DataFrame, db_path: str | Path = DB_PATH) -> None:
    """Replace the students table with the complete calculated dataset."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        data.to_sql("students", conn, if_exists="replace", index=False)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_students_sid ON students (sid)")


def load_from_sqlite(db_path: str | Path = DB_PATH) -> pd.DataFrame:
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query("SELECT * FROM students", conn)


def initialize_database(source_path: str | Path = DEFAULT_SOURCE, db_path: str | Path = DB_PATH) -> str:
    """Create/update DB from source, or keep an existing populated DB if input is absent."""
    if Path(source_path).exists():
        data = calculate_scores(load_source_data(source_path))
        save_to_sqlite(data, db_path)
        return f"{len(data)}명의 점수를 계산해 SQLite에 저장했습니다."
    if Path(db_path).exists():
        try:
            data = load_from_sqlite(db_path)
            if not data.empty:
                return f"입력 파일이 없어 기존 데이터베이스의 {len(data)}명을 사용합니다."
        except (sqlite3.Error, pd.errors.DatabaseError):
            pass
    # Even without source data, initialize a valid empty DB/table for first launch.
    empty_columns = REQUIRED_COLUMNS + ["att", "total", "rank", "grade"]
    save_to_sqlite(pd.DataFrame(columns=empty_columns), db_path)
    return f"입력 데이터가 없습니다. {source_path}에 scr.csv 또는 Excel 파일을 넣어 주세요."


def encouragement(grade: str) -> str:
    messages = {
        "A": "훌륭한 성과예요! 꾸준히 노력한 결과입니다. 지금의 좋은 흐름을 이어가세요.",
        "B": "잘 해냈어요! 탄탄한 실력을 쌓고 있습니다. 조금만 더 도전하면 더 큰 성장을 이룰 거예요.",
        "C": "수고 많았어요. 이번 결과를 발판 삼아 취약한 부분을 하나씩 보완하면 충분히 더 나아질 수 있어요.",
        "F": "이번 결과가 여러분의 가능성을 결정하지 않아요. 잠시 숨을 고르고, 다음 기회에 다시 도전해 봐요. 응원합니다!",
    }
    return messages.get(grade, "앞으로의 도전을 응원합니다!")


def reset_lookup() -> None:
    st.session_state["lookup_done"] = False
    st.session_state["lookup_result"] = None
    st.session_state["sid_input"] = ""
    st.session_state["name_input"] = ""


def render_dashboard(data: pd.DataFrame) -> None:
    st.title("STAT2030 성적 조회")
    st.caption("성적 분포를 확인하고 학번과 이름으로 개인 성적을 조회하세요.")
    left, right = st.columns(2)
    with left:
        st.subheader("등급별 분포")
        counts = data["grade"].value_counts().reindex(GRADE_ORDER, fill_value=0)
        st.bar_chart(counts.rename_axis("등급").to_frame("학생 수"))
    with right:
        st.subheader("총점 분포")
        st.bar_chart(data["total"].value_counts(bins=10, sort=False).sort_index().rename_axis("점수 구간").to_frame("학생 수"))

    st.subheader("개별 성적 조회")
    with st.form("lookup_form"):
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("학번", key="sid_input")
        with col2:
            st.text_input("이름", key="name_input")
        submitted = st.form_submit_button("조회")
    if submitted:
        sid = st.session_state.get("sid_input", "").strip()
        name = st.session_state.get("name_input", "").strip()
        matches = data[(data["sid"].astype(str).str.strip() == sid) & (data["name"].astype(str).str.strip() == name)]
        st.session_state["lookup_result"] = matches.iloc[0].to_dict() if not matches.empty else None
        st.session_state["lookup_done"] = True

    if st.session_state.get("lookup_done"):
        row = st.session_state.get("lookup_result")
        if row is None:
            st.error("일치하는 학생을 찾을 수 없습니다. 학번과 이름을 확인해 주세요.")
        else:
            st.success("성적을 조회했습니다.")
            st.subheader(f"{row['name']} 학생의 성적")
            details = pd.DataFrame(
                {"항목": ["학번", "이름", "중간", "기말", "출석", "과제", "총점", "순위", "등급"],
                 "결과": [row["sid"], row["name"], row["mid"], row["fin"], row["att"], row["hw"], row["total"], row["rank"], row["grade"]]}
            )
            st.table(details.set_index("항목"))
            st.info(encouragement(str(row["grade"])))
        st.button("조회 완료", on_click=reset_lookup)


def main() -> None:
    st.set_page_config(page_title="STAT2030 성적 조회", page_icon="📊", layout="wide")
    if "lookup_done" not in st.session_state:
        reset_lookup()
    try:
        status = initialize_database()
        data = load_from_sqlite()
    except (OSError, ValueError, sqlite3.Error, pd.errors.ParserError) as exc:
        st.error(f"데이터 처리 중 오류가 발생했습니다: {exc}")
        st.stop()
    if data.empty:
        st.title("STAT2030 성적 조회")
        st.info(status)
        st.caption("CSV 헤더는 sid,name,dept,mid,fin,absent,hw 형식이어야 합니다.")
        return
    render_dashboard(data)


if __name__ == "__main__":
    main()
