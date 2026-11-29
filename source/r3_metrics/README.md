# r3_metrics — R3 월 지표·Q1 분석

R2의 Hive 원천 테이블 `posts`, `users`, `votes`를 Spark로 읽어 월별 네 지표와 사이트별 변화량, 군별 중앙값, 독립 순위합 순열검정·Holm 보정, 2019 지수를 생성합니다.

수업 VM 환경은 CentOS 6.6 / CDH 5.4.3 / Spark 1.3 / Java 7 / Python 2.7.8입니다. VM 실행에는 추가 pip 설치가 필요하지 않습니다.

## 실행 전 확인

- [R2 README](../r2_storage/README.md)의 서비스 기동·원천 테이블 생성·적재·파티션 등록이 완료돼 있어야 합니다.
- category와 size-matched 모두 R1 `parser_version=v0.4-rc1`, `dump_date=2024-04-02` 입력을 사용합니다. 실행 중 R1/R2 입력을 변경하지 않습니다.
- 분석은 R2 API나 서빙 테이블이 아니라 Hive 원천 테이블을 읽습니다.
- 아래 명령은 저장소 루트에서 `source/r3_metrics`로 이동해 실행합니다. 실행마다 새로운 run-id를 사용합니다.

| 선정안 | 범위·선정 기준 | 입력 예시 | 전체 결과 |
|---|---|---|---:|
| `category` (기본) | A12/B12, A 판정 27/30 이상, 기존 A군 카테고리 비율 반영 | `/project/parquet`, `qa_decline` | 1,512행 |
| `size-matched` | A12/B12, 2022년 1~10월 질문 수 기준 1:1 매칭 | 별도 입력과 DB 필요 | 1,512행 |

두 표본의 B12는 동일하며 합집합은 34사이트입니다. R2의 category 24사이트만 준비된 경우 규모 매칭 전체를 실행할 수 있다고 가정하지 않습니다. 선정 목록은 `load/scopes/<선정안>/sites.txt`, 설정과 군은 같은 폴더의 `config.json`, `selected_sites.json`입니다.

## 1. 카테고리 24사이트 실행

```bash
cd source/r3_metrics
export R3_PYTHON=/usr/local/bin/python2.7
# 검증 VM에서 사용한 HDFS 클라이언트 JVM 기동 성능 설정
export HADOOP_CLIENT_OPTS="${HADOOP_CLIENT_OPTS:-} -XX:+TieredCompilation -XX:TieredStopAtLevel=1"
sha256sum -c SHA256SUMS.txt

RUN_ID="category-$(date -u +%Y%m%dT%H%M%SZ)"
bash load/preflight_check.sh --scope category --run-id "$RUN_ID"
bash load/run_r3.sh --scope category --input-mode hive \
  --hive-database qa_decline --input-root /project/parquet --run-id "$RUN_ID"

cat "results/$RUN_ID/validated.json"
hdfs dfs -cat "/project/statistics/$RUN_ID/_R3_SUCCESS.json"
```

전체 성공 조건은 `complete=true`, `full_scope=true`, `target_sites=24`, `rows=1512`입니다. 사이트당 2019-01~2024-03의 63행을 보존하며 관측 불가능한 값은 NULL입니다.

먼저 한 사이트만 계산하려면 `--site civicrm.stackexchange.com`을 추가합니다. 이 경우 63행·`full_scope=false`인 부분 성공이며 전체 A/B 통계를 생성하지 않습니다. 사전 점검은 파일·환경·status 검사이며 실제 Hive 연결·스키마·행 수 검사는 Spark 실행에서 수행합니다.

## 2. 질문 규모 매칭 24사이트 실행

다음은 검증 VM의 실제 별도 입력 경로와 DB입니다. 다른 VM에서는 R2가 등록한 해당 24사이트의 경로와 DB로 변경합니다.

```bash
MATCHED_RUN_ID="matched-$(date -u +%Y%m%dT%H%M%SZ)"
bash load/run_r3.sh --scope size-matched --input-mode hive \
  --input-root /project/parquet_size_matched_20261128 \
  --hive-database qa_decline_size24 --run-id "$MATCHED_RUN_ID"

cat "results/$MATCHED_RUN_ID/validated.json"
```

두 선정안의 결과는 별도 실행 경로로 보관합니다. 과거 130사이트 재현용 `--scope legacy130`은 A118/B12·8,190행·R1 v0.3 계약을 유지하며, 현재 24사이트 분석이나 VM 전체 완료와 혼동하지 않습니다.

## 3. 결과 확인과 R4 전달

| 결과 | 위치·내용 |
|---|---|
| 월 지표 Parquet | HDFS `/project/statistics/<run-id>/site_metrics_monthly` 디렉터리 전체 |
| 월 지표 CSV | `results/<run-id>/site_metrics_monthly.csv`, 같은 7열, NULL은 빈 칸 |
| 지수·Q1 통계 | `monthly_indices.csv`, `site_changes.csv`, `statistical_tests.csv`, `group_monthly.csv` |
| 보고서·차트 | 같은 결과 폴더의 `REPORT_KO.md`, `charts/` |
| 검증·감사 | `validated.json`, `monthly_metrics_audit.json`, 사이트별 `quality.json` |
| 실행 로그 | `batch_logs/<run-id>/` |

R4에는 월 지표, 2019 지수, Q1 결과표와 `validated.json`, **실행한 선정안의** 설정·사이트 목록을 함께 전달합니다. 규모 매칭 결과에 기본 category 목록을 붙이지 않습니다. 결과·덤프·로그·ZIP은 Git에 추가하지 않습니다.

현재 저장소의 실행 파이프라인은 월 지표와 기존 독립 순위합 순열검정·Holm을 생성합니다. 별도 호스트에서 보완한 bootstrap CI·매칭 쌍 검정·DIY/도메인 요약은 아직 이 파이프라인에 통합되지 않았습니다. Q2 실행은 [r4_q2 README](../r4_q2/README.md)를 따릅니다.

## 4. R2 서빙 게시

`validated.json`과 HDFS `_R3_SUCCESS.json`의 전체 성공을 확인한 후, R2의 고정 서빙 경로 게시 도구를 사용합니다. 아래 명령은 조회 데이터를 실제로 교체합니다.

```bash
# source/r3_metrics에서 이동. RUN_ID는 게시할 성공 실행 ID입니다.
cd ../r2_storage
bash load/publish_serving.sh metrics "$RUN_ID" --dry-run
bash load/publish_serving.sh metrics "$RUN_ID"
impala-shell -q 'SELECT COUNT(*), COUNT(DISTINCT site) FROM qa_decline.site_metrics_monthly;'

# Q2는 R4의 별도 Python 3 실행 결과 폴더를 게시합니다.
# bash load/publish_serving.sh q2 /actual/path/to/q2-output
```

기본 주 분석 category를 서빙하고 규모 매칭은 별도 민감도 결과로 구분합니다. 두 결과를 한 서빙 테이블에 합치지 않습니다. `sql/register_serving.hql`은 LOCATION을 직접 바꾸는 대안이므로 고정 경로 게시 절차와 혼용하지 않습니다. API 기동·확인은 R2 README를 따르며 기존 API의 60초 캐시도 고려합니다.

## 입력·출력 계약과 실행 옵션

입력 데이터 열은 다음과 같고 `site STRING, year INT`는 파티션입니다. `creation_date`는 UTC Unix 초, `month`는 정수 1~12입니다.

| 입력 | 데이터 열 순서 |
|---|---|
| posts | `id BIGINT, post_type_id INT, creation_date BIGINT, parent_id BIGINT, month INT` |
| users | `id BIGINT, creation_date BIGINT, month INT` |
| votes | `id BIGINT, vote_type_id INT, creation_date BIGINT, month INT` |

`<input-root>/_status/<site>.<table>.json`의 사이트·테이블·버전·dump_date·행 수·등록 연도를 검증합니다. Hive 입력은 연도 폴더 내 여러 Parquet part 파일을 허용합니다. `--input-mode parquet` 직접 읽기는 R1의 `part-YYYY.parquet` 이름 계약을 사용합니다.

출력 7열 순서는 `site STRING, month STRING, domain_group STRING, questions_count BIGINT, new_users_count BIGINT, answered_rate DOUBLE, downvote_ratio DOUBLE`입니다. 키는 `(site, month)`, 월은 `YYYY-MM`, 비율은 0~1이며 NULL과 0을 구분합니다. 답변창은 7일입니다. 건수·투표는 2024-02, 답변률은 2024-01까지 유효하고 이후 값은 NULL입니다. 정의는 [METHODS_KO.md](docs/METHODS_KO.md)를 참고하세요.

| 옵션 | 기본값 |
|---|---|
| `--scope`, `--input-mode` | `category`, `hive` |
| `--input-root`, `--hive-database` | `/project/parquet`, `qa_decline` |
| `--hive-conf-dir` | `/etc/hive/conf` 또는 `HIVE_CONF_DIR` |
| `--output-base` | `/project/statistics` |
| `--work-root`, `--log-root` | 패키지의 `results`, `batch_logs` |
| `--driver-memory` | `1024m` |

Spark SQL shuffle 파티션은 16개입니다. 이는 과거 2개 파티션의 대규모 votes ID 검사에서 발생한 heap 부족을 해결하고 실제 VM에서 검증한 설정입니다. 기본값을 바꾸지 않고 전체 계산을 통과했습니다. 별도 Spark 설정은 `R3_SPARK_CONF_DIR`로 지정하며, HDFS 입력·출력 옵션은 `/project/...` 형식을 사용합니다.

## VM 재현 검증과 오류 확인

2026-11-29에 원격 커밋 `6c8e41b`의 Git 파일 87개를 원문 바이트로 대조하고, 소스·설정 패치와 driver 메모리 옵션 덮어쓰기 없이 재실행했습니다.

| 선정안 | 실제 실행 ID | 결과 |
|---|---|---|
| category | `git-category-20261129-01` | 24사이트·1,512행, 기존 감사 21,168셀 불일치 0 |
| size-matched | `git-size-matched-20261129-01` | 24사이트·1,512행, 기존 감사 21,168셀 불일치 0 |

두 실행 모두 Q1·지수 등 CSV 5개가 기존과 같았고, Spark Parquet 재읽기와 Impala의 전체 7열 실제 값 조회·대조를 통과했습니다. 실행 전후 Git 소스도 동일했습니다. 검증 당시 VM 단위 테스트 54개와 Spark 합성 시험이 통과했습니다. 원시 로그·임시 검증 스크립트·산출물은 이 저장소에 포함하지 않습니다.

실패 시 `results/<run-id>/failure.json`, `batch_logs/<run-id>/failure.json` 및 사이트 로그를 확인하고, 원인을 해결한 뒤 **새 run-id**로 재실행합니다. 같은 입력을 다른 프로세스에서 갱신하거나 기존 결과 경로를 덮어쓰지 않습니다. 기존 유지보수 테스트는 `python -B -m unittest discover -s tests -p 'test_*.py' -v`로 실행할 수 있으며, 파일 변경 후 `python tools/update_manifest.py`로 체크섬을 갱신합니다.
