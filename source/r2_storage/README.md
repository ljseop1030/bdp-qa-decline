# r2_storage — R2 저장·서빙 (Stack Exchange Q&A 쇠퇴 추적)

수업 실습 VM(CDH 5.4.3, Hive 1.1, Impala 2.2, 시스템 Python 2.6)에서 추가 설치 없이 동작합니다.

| 경로 | 내용 |
|---|---|
| `sql/create_tables.hql` | 원천 테이블 `qa_decline.{posts,users,votes}` (site→year 파티션, EXTERNAL, LOCATION `/project/parquet/<table>`) |
| `sql/create_serving_test.hql` | 서빙 테이블 `qa_decline.site_metrics_monthly` (LOCATION `/project/serving/site_metrics_monthly`) |
| `sql/create_serving_q2.hql` | 서빙 테이블 `site_trend_model`·`site_trend_summary`(Parquet), `q2_group_summary`(CSV) — R4 Q2 v2 열 순서 |
| `sql/load_serving_test_from_csv.hql` | (테스트 데이터 전용) TSV → 텍스트 테이블 → Hive가 Parquet v1로 다시 쓰기. R3 노션 첨부본이 Parquet v2라 Impala 2.2가 거부해서 사용 |
| `load/register_partitions.py` | R1 status 기반 파티션 등록 (MSCK REPAIR 대체), SKIP/REPLACE, Impala REFRESH, 행 수 검증 |
| `load/publish_serving.sh` | R3 결과(`_R3_SUCCESS.json` full_scope 확인) / R4 결과를 고정 서빙 경로로 교체 게시 (이전 파일은 `_prev`로 이동) + REFRESH |
| `load/check_site.sh` | 사이트 단위 무결성 스냅샷 (행 수, 고유 id, 중복 id, 합계, 파티션 수) |
| `api/r2_api.py` | 조회 API (포트 8100): `/api/meta`, `/api/sites`, `/api/metrics`, `/api/trend`, `/api/group_summary` |
| `api/start_api.sh`, `api/stop_api.sh` | API 기동/중지 (nohup, 로그 `/data/work/r2/logs/api.log`) |
| `tests/api_smoke.sh` | API 엔드포인트·오류 코드·CORS 점검 (Q2 테이블이 있으면 `/api/trend`도) |
| `tests/partition_bench.sh` | 파티션 효과 측정: 고정 쿼리 3개 × 파티션/비파티션 × Impala(+Hive), 파일 수·크기 |

## 순서
```bash
# 0) 서비스 기동 (ZooKeeper 먼저)
for s in zookeeper-server hive-metastore hive-server2 impala-state-store impala-catalog impala-server; do
  sudo service $s status >/dev/null 2>&1 || sudo service $s start; done

# 1) 테이블 (1회)
hdfs dfs -mkdir -p /project/parquet/_status /project/serving
hive -f sql/create_tables.hql            # 원천 posts/users/votes
hive -f sql/create_serving_test.hql      # site_metrics_monthly
hive -f sql/create_serving_q2.hql        # site_trend_model, site_trend_summary, q2_group_summary
for t in posts users votes site_metrics_monthly site_trend_model site_trend_summary q2_group_summary; do
  impala-shell -q "INVALIDATE METADATA qa_decline.$t"; done

# 2) 원천 데이터 등록 — R1 선정 24개 사이트 릴리스(r1-data-selected24-20261128)를 쓰는 경우
#    zip을 VM에 풀고 패키지 루트(data/, r2/ 가 보이는 곳)에서. API가 돌고 있으면 먼저 api/stop_api.sh
sha256sum -c SHA256SUMS.txt
/usr/local/bin/python2.7 r2/receive_r2.py --execute --readers-paused   # → R2_IMPORT=PASS units=72 (1코어 VM 약 3.5시간)
/usr/local/bin/python2.7 r2/register_and_verify_r2.py --execute        # → HIVE_IMPALA_ACCEPTANCE=PASSx144 (약 1시간)
#    (R1 status를 직접 받은 경우) 이 폴더에서: python load/register_partitions.py --parser-version v0.4-rc1 [--site <host>] [--dry-run]

# 3) 서빙 게시 — R3·R4 결과가 나온 뒤 (이전 파일은 /project/serving/_prev/ 로 이동, 삭제 없음, 끝에 REFRESH)
bash load/publish_serving.sh metrics <R3 run-id>     # 입력: /project/statistics/<run-id>/ (+ _R3_SUCCESS.json complete·full_scope)
bash load/publish_serving.sh q2 <R4 Q2 결과 폴더>     # 입력: 로컬 폴더의 site_trend_model.parquet, site_trend_summary.parquet (+ q2_group_summary.csv)
#    맨 뒤에 --dry-run 을 붙이면 할 일만 출력

# 4) API (포트 8100)
api/start_api.sh && tests/api_smoke.sh http://localhost:8100 <site>   # Q2가 게시돼 있으면 /api/trend 도 점검
#    웹: http://localhost:8000/?api=http://localhost:8100   중지: api/stop_api.sh

# 5) (선택) 파티션 효과 측정 — 결과 예시는 tests/RESULTS_2026-11-28_selected24.md
bash tests/partition_bench.sh setup && bash tests/partition_bench.sh run <site> 3 && bash tests/partition_bench.sh files
```

## 등록 규칙 (11/21 결정)
- status JSON이 있고 `dump_date=2024-04-02`, `parser_version`=`--parser-version` 값(기본 v0.3, R1 v0.4-rc1 전달분은 명시), `years` = HDFS의 실제 `year=` 디렉터리일 때만 등록.
- ledger(`/data/work/r2/ledger.json`)와 비교: 같은 `finished_at` → SKIP, 바뀌면 → REPLACE(없어진 연도 DROP, 새 연도 ADD, REFRESH). append 없음.
- 등록 후 Impala `COUNT(*)` = status `rows`가 아니면 해당 site 파티션을 내리고 FAIL.
- status가 없는 사이트는 건드리지 않음 (MSCK는 처리 중·중단된 디렉터리까지 등록할 수 있어서 사용하지 않음).

## API 규칙
롱 포맷, 월 `YYYY-MM`, 결측 `null`과 0 구분, `index_2019`는 2019년 12개월이 모두 있고 평균 > 0일 때만 계산.
오류 `{"error":{"code","message"}}`: 400 `INVALID_METRIC`/`INVALID_RANGE`/`TOO_MANY_SITES`, 404 `SITE_NOT_FOUND`, 503 `QUERY_FAILED` (없는 경로는 404 `NOT_FOUND`).
