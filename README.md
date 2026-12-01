# grading — STAT2030 성적 조회

## 환경
- 프로젝트: `/home/kimyo/prj/grading`
- 가상환경: `grading/` (uv)
- 입력 데이터: `data/scr.csv` (CSV 또는 `data/scr.xlsx`)
- 데이터베이스: `stat2030.db`

필수 열: `sid,name,dept,mid,fin,absent,hw`

## 설치 및 실행
```bash
cd /home/kimyo/prj/grading
uv sync
uv run streamlit run app.py
```
브라우저에서 `http://localhost:8501`을 엽니다.

입력 파일을 지정된 경로에 넣으면 앱 시작 시 점수와 등급을 계산해 `students` 테이블에 저장합니다. 다음 실행부터는 입력 파일이 없어도 DB를 조회할 수 있습니다. CSV 인코딩은 UTF-8 또는 CP949를 지원합니다.

SQLite는 Python 표준 라이브러리 `sqlite3`를 사용하므로 별도 패키지 설치가 필요하지 않습니다.

## 검증
```bash
uv run python -m pytest -q
```
