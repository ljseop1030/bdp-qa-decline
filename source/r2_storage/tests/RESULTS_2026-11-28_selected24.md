# R1 선정 24개 사이트 반입·등록 + 파티션 효과 측정 (2026-11-28, R2 VM)

환경: Cloudera Training VM cdh5.4.3 (Hive 1.1.0, Impala 2.2.0), 1코어 / 3 GB, impalad 단일 노드, `/usr/local/bin/python2.7`.
입력: R1 릴리스 `r1-data-selected24-20261128` → `R1_SELECTED24_R2_HANDOFF_20261128.zip` (118,315,589 B, sha256 f89f9952…aa42fde5)
- 72단위 (24사이트 × posts/users/votes), status 72개 모두 `parser_version=v0.4-rc1`, `dump_date=2024-04-02`, 연도 파티션 959개

## 1. 반입·등록 (R1 도구 `r2/receive_r2.py`, `r2/register_and_verify_r2.py`, 내부에서 `load/register_partitions.py` 사용)
| 단계 | 결과 | 소요 |
|---|---|---|
| `sha256sum -c SHA256SUMS.txt` | 1214/1214 OK | – |
| 계획 모드 | NEW 57 / REPLACE 15 / SKIP_IDENTICAL 0, HDFS 쓰기 0 | 16 min 03 s |
| 반입 `--execute --readers-paused` | `R2_IMPORT=PASS units=72` | 3 h 29 min 39 s |
| 등록·검증 `--execute` | `R2_REGISTRATION=PASS; REPEAT=SKIPx72; HIVE_IMPALA_ACCEPTANCE=PASSx144` | 58 min 41 s |

- REPLACE 15 = Phase 1에 R2 로더로 넣었던 5사이트(gardening, interpersonal, parenting, pets, woodworking) × 3테이블. 기존 디렉터리는 `/project/r2_handoff/r1_import_<id>/backup/`으로 이동 보관 (삭제 없음).
- 반입이 오래 걸린 이유: HDFS 파일 작업마다 `hdfs dfs` JVM을 새로 띄움 (단위당 약 2.5분).
- 최초 등록 NEW 72 / FAIL 0, 재실행 SKIP 72. REFRESH 3테이블. 파티션 LOCATION 193 → 959 확인.
- 등록·검증 내역: HDFS bytes 확인 약 24분, 최초 등록 4분 22초, 재실행 14초, REFRESH·LOCATION 재확인 약 4분, Hive/Impala 대조 23분 33초.
- 등록 직후 첫 Impala `COUNT(*)`(posts)는 약 10분 (REFRESH 뒤 메타데이터 첫 적재). 이후 쿼리는 수 초.

| 테이블 | 전체 (30사이트) | 선정 24사이트 | R1 기대값 |
|---|---:|---:|---:|
| posts | 3,752,109 | 3,304,101 | 3,304,101 |
| users | 3,123,280 | 2,782,659 | 2,782,659 |
| votes | 20,386,927 | 18,810,740 | 18,810,740 |

- 범위 밖 6사이트(beer, craftcms, cs, drupal, emacs, vi)는 반입 전과 행 수 동일.
- HDFS: DFS Used 477.84 MB → 667.63 MB, 여유 95.64 GB. `du`: posts 44.4M, users 27.5M, votes 123.7M.
- 이후 API smoke 14 passed, 0 failed (서빙 테이블은 아직 테스트 데이터).

## 2. 파티션 효과 (`tests/partition_bench.sh`, 3회 평균, 웜업 1회 제외)
비교: `qa_decline.{posts,votes}` (site→year 파티션) vs `qa_decline_bench.*_flat` (같은 행, 비파티션). 측정 사이트 = 선정 24개 중 votes 최다 unix(3,153,646) / 최소 crafts(30,500).

| 쿼리 | 테이블 | 엔진 | unix (s) | crafts (s) | partitions | 스캔 (unix / crafts) |
|---|---|---|---:|---:|---|---|
| Q1 한 사이트·2022년 COUNT | votes | Impala | 0.75 | 0.60 | 1/403 | 1.95 MB / 16.6 KB |
| Q1 | votes_flat | Impala | 1.68 | 2.04 | 1/1 | 103.1 MB |
| Q2 한 사이트 월별 질문 수 | posts | Impala | 1.00 | 0.77 | 17/404 · 9/404 | 7.03 MB / 92.8 KB |
| Q2 | posts_flat | Impala | 1.11 | 1.02 | 1/1 | 41.3 MB |
| Q3 전체 사이트 GROUP BY | votes | Impala | 4.40 | 4.07 | 403/403 (파일 1154) | 123.4 MB |
| Q3 | votes_flat | Impala | 1.94 | 1.78 | 1/1 | 103.1 MB |
| Q2 | posts | Hive | 51.70 | 50.16 | – | – |

- 사이트를 고르는 쿼리(Q1)는 파티션 쪽이 2.2~3.4배 빠르고 스캔량 1/50 이하.
- 필터 없는 전체 스캔(Q3)은 파티션 쪽이 약 2.3배 느림 → 작은 파일 1154개를 여는 비용.
- 같은 Q2를 Hive로 하면 Impala보다 약 50~65배 느림 (MapReduce 기동 비용).

| 테이블 | 디렉터리 | 파일 | bytes | site·year 파티션 | site·year·month로 나누면 | MB/파일 현재 | 월 분할 시 |
|---|---:|---:|---:|---:|---:|---:|---:|
| posts | 435 | 805 | 46,549,392 | 404 | 4,348 | 0.055 | 0.010 |
| users | 418 | 710 | 28,852,581 | 387 | 4,269 | 0.039 | 0.006 |
| votes | 434 | 1,361 | 129,760,699 | 403 | 4,388 | 0.091 | 0.028 |

- month까지 나누면 파일당 수십 KB 이하로 작아져 Q3 같은 전체 스캔이 더 느려짐 → site→year 유지 근거.

## 3. 측정 중 발견한 버그
- `impala_plan`이 Impala 2.2 EXPLAIN 형식(`partitions=1/403 files=1 size=1.95MB`)을 못 읽어 TSV의 partitions/size가 `-`로 기록됨. 위 표의 partitions·스캔 값은 같은 쿼리의 EXPLAIN을 따로 돌린 결과. 이 커밋에서 grep 수정.
