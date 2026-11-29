# r4_q2 — Q2 추세 모델 (R4 김경윤)

LLM 이후 변화가 기존 추세의 연장인지 단절인지, 크기는 얼마인지 잰다 (Q2 방법 v2).

**재현 경로는 VM 안에서 끝난다 (11/29).** `q2_trend_model_vm.py`는 같은 방법을 VM 기본 Python(2.6/2.7) 표준 라이브러리만으로 구현한 버전이다. 추가 설치가 없고, 11/28 최종 결과(`q2_trend_model_v2.py`, Python 3)와 모든 출력 셀이 같다(아래 「VM 실행」). 조교 답변(11/25, VM에 추가 프로그램 설치 불허)에 맞춘 것이다.
`q2_trend_model_v2.py`(Python 3 + numpy/pandas/pyarrow)는 개발·대조용으로 남긴다.

| 파일 | 역할 |
|---|---|
| `q2_trend_model_vm.py` | **VM용 (재현 기준).** v2와 같은 방법·출력, Python 2.6/2.7 표준 라이브러리만 사용, CSV 출력 → R2 `publish_serving.sh q2`가 Parquet 서빙 테이블로 변환 |
| `run_q2_vm.sh` | VM에서 Hive `site_metrics_monthly` 읽기 → 모델 → (선택) 기준 결과와 대조 → R2 서빙 게시 |
| `compare_q2_outputs.py` | 두 출력 폴더를 셀 단위로 비교 (Python 2.6+ 표준 라이브러리) |
| `q2_trend_model_v2.py` | (개발·대조용, VM 밖 Python 3) 사이트별 추세 적합·반사실·placebo, A vs B DID + 사이트 단위 순열검정 → `site_trend_model`, `site_trend_summary`, `q2_group_summary` |
| `make_synthetic.py` | 정답을 아는 합성 데이터 (방법 검증용) |
| `build_ui_data.py` | 결과를 목 UI용 `pilot_data.js`로 변환 (is_primary 모델만) |

## VM 실행 (재현 기준)
전제: R2가 `qa_decline.site_metrics_monthly`에 R3 결과를 게시한 상태 (`publish_serving.sh metrics <run-id>`), Hive/Impala 기동.
```bash
cd source/r4_q2
bash run_q2_vm.sh                                   # 모델 → /data/work/r4_q2/out_<시각> → 서빙 게시
bash run_q2_vm.sh /data/work/r4_q2/out1 <11/28 기준 CSV 폴더>   # 기준과 셀 단위 대조 후 게시 (불일치면 중단)
# 모델만:  python q2_trend_model_vm.py --table qa_decline.site_metrics_monthly --n-perm 9999 --seed 527 --out out
#          python q2_trend_model_vm.py --input site_metrics_monthly.csv --out out    (R3 로컬 CSV)
```
- Python: 기본 `python`(VM 시스템 2.6). `R4_PYTHON=/usr/local/bin/python2.7`로 바꿔도 된다. pip·numpy 불필요.
- 입력은 기본 `hive -S -e`로 읽는다 (DOUBLE을 자릿수 손실 없이 받음). `--engine impala`도 가능.
- 순열검정은 numpy `RandomState(527)`의 난수열을 표준 라이브러리로 그대로 재현한다 → p값까지 v2와 같다.
- DID 순열은 site별 조각을 미리 계산해 합치는 방식이라 빠르다 (24사이트·9,999회, 개발 PC 약 7초).
- `--no-loo`여도 `q2_group_summary`는 31열을 유지한다 (loo 두 열은 빈칸). v2는 이 경우 열을 빼서 R2 DDL과 어긋났다.
- 대조 결과 (11/29, 개발 PC에서 Python 3로 실행해 확인): 카테고리·규모 맞춤 입력 모두 11/28 최종 출력과 불일치 0셀 (site_trend_model 142,272셀, site_trend_summary 4,608셀, q2_group_summary 124셀). `--log1p`, `--exclude-site`, 4:4 전수 순열(exact)도 v2와 0셀 차이.
- 아직 남은 확인: 실제 VM(Python 2.6/2.7)에서 한 번 돌려 위 대조를 반복 (`run_q2_vm.sh`에 기준 폴더를 주면 자동). 코드는 2.6 문법·표준 라이브러리 범위로만 작성했다.

## (참고) v2 실행 — VM 밖, 개발·대조용
```bash
pip install numpy pandas pyarrow
# 입력: R3 site_metrics_monthly (parquet / csv / json)
# 사이트 목록: R3 selected_sites.json 형식 {"sites": {"host": "A"|"B"}} 그대로 사용 (하드코딩 없음)
python3 q2_trend_model_v2.py \
  --input site_metrics_monthly.parquet \
  --sites ../r3_metrics/load/selected_sites.json \
  --n-perm 9999 --seed 527 \
  --out out
```
- 순열검정: 가능한 조합 수 ≤ `--n-perm`이면 전수 열거(exact), 넘으면 몬테카를로(random). 12 vs 12는 C(24,12)≈270만이라 몬테카를로.
- 출력 Parquet: version 1.0, data page v1, Snappy, 사전 인코딩 끔 (Impala 2.2.0 호환).
- 결과(`out/`)는 커밋하지 않는다 (.gitignore).
- R2 서빙 형식 (11/28 요청): `site_trend_summary.note`는 값이 모두 비어도 STRING 열로 저장한다. `q2_group_summary` 열 이름에는 하이픈을 쓰지 않는다 (예: `did_placebo_2020_07`). `q2_group_summary`도 Parquet으로 함께 낸다.
- 11/28 최종 실행: R3 `selected24-20261128-02`(카테고리)와 `size-matched24-20261128-01`(규모 맞춤)을 같은 명령으로 실행했다. R2 서빙에는 카테고리 버전만 쓴다.

## 사양 (팀 합의, 바꾸지 말 것)
적합 2019-01~2022-11, 기준 2022-12, 평가 ~2024-02 (answered_rate ~2024-01). 건수는 로그 적합 + Duan smearing, 비율은 원값(%p).
placebo 2020-07 / 2021-01 / 2021-07 / 2021-11 (12개월 창). DID = 사이트 FE + 연월 FE + A×post.
