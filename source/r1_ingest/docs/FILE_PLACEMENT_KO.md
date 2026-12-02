# 기존 파일과 새 파일을 어디에 올리는가

기준 저장소: `https://github.com/ljseop1030/bdp-qa-decline`.

현재 Windows 작업 폴더는 `C:\BigData\R1_Work`, 제출용 Git 복사본은 `C:\BigData\Git\bdp-qa-decline`이다. Git 복사본으로 실제 데이터 처리 폴더 전체를 옮길 필요가 없다. 제공된 업로드 묶음에는 필요한 소스와 작은 증빙 파일이 이미 선별되어 있다.

## Git에 커밋하는 파일

| 원래 자료 / 새로 제공하는 자료 | 저장소 안의 정확한 위치 | 옮기는 방법 |
| --- | --- | --- |
| 성공한 배치 원본 31개 + 호스트 상태 저장 수정본 2개 | `source/r1_ingest/clean_vm_v1/R1_XML_BATCH_v1/` | 제공 묶음의 보존본을 복사한다. 현재 작업 폴더 전체를 복사하지 않는다. |
| 새 전체 24사이트 진입 스크립트, 설치·상태·사전 검사 도구 | `source/r1_ingest/clean_vm_v1/R1_FULL24_REPRO_v1/` | 제공 묶음에 들어 있다. 내부 원본 ZIP은 Release에만 포함된다. |
| 영어 전체 재현 매뉴얼·한국어 빠른 안내 | `source/r1_ingest/docs/REPRODUCTION_MANUAL_EN.md`, `QUICKSTART_KO.md` | 제공 묶음에 들어 있다. |
| 입력/출력 계약·검증 상태·이번 Git 업로드 안내 | `source/r1_ingest/docs/` | 제공 묶음에 들어 있다. |
| 실제 결과의 COVERAGE·EXPORT_RECEIPT·체크섬 목록 | `source/r1_ingest/evidence/20261130/archive/` | 업로드된 실제 `delivery.tar.gz`에서 그대로 추출해 두었다. |
| 사이트/테이블/단위별 검증 요약과 보고서 근거 | `source/r1_ingest/evidence/20261130/audit/` | 기존 최종 자료의 검증 기록을 그대로 포함했다. |
| 사용자 출력에 남은 배치 시간 기록 | `source/r1_ingest/evidence/20261130/BATCH_TIMING_FROM_USER_OUTPUT.json` | 대화 전사라는 출처를 명시해 포함했다. |
| 24사이트 목록·원천 아카이브 파일명·해시·입수 안내 | `data_acquisition/selected24/` | 제공 묶음에 들어 있다. |
| Git 줄바꿈 보호 및 업로드 파일 검증 도구 | 각 R1 폴더의 `.gitattributes`, `source/r1_ingest/tools/`, `GIT_FILE_MANIFEST.json` | 복사 도구가 숨김 파일을 포함해 배치한다. |

## GitHub Release에 첨부하는 파일

새 Release 태그: `r1-clean-vm-selected24-20261202`.

| 파일 | 원본 / 준비 위치 | 역할 |
| --- | --- | --- |
| `R1_FULL24_REPRO_v1.zip` | 업로드 묶음의 `release_assets/`에 포함 | 전체 24사이트용 실제 실행 패키지. GitHub 자동 Source code ZIP 대신 이 파일을 사용한다. |
| `R1_FULL24_REPRO_v1.zip.sha256` | 같은 폴더에 포함 | 위 실행 패키지 체크섬 |
| `delivery.tar.gz` | VM의 `/home/training/r1_clean_runs/selected24_batch_v1/delivery.tar.gz` 또는 이미 전달한 동일 파일 | 실제 Parquet 959개와 전체 세부 증빙. 107,600,237바이트. |
| `R1_FINAL_MATERIALS_20261130.zip` | 업로드 묶음의 `release_assets/`에 포함 | R1 발표자료·보고서·그림·매뉴얼 묶음 |
| `R1_FINAL_MATERIALS_20261130.zip.sha256` | 같은 폴더에 포함 | 위 자료 묶음 체크섬 |
| `RELEASE_SHA256SUMS.txt` | 같은 폴더에 포함 | 실행 패키지·실제 결과·최종 자료의 해시 목록 |

`PREPARE_RELEASE_FILES.ps1 -DeliveryArchive <현재 결과 파일 경로>`가 기존 결과를 해시로 확인한 뒤 위 폴더에 복사한다. 이 단계는 데이터 압축 해제나 파싱을 실행하지 않는다.

## 현재 컴퓨터에 보관하는 파일

| 파일 | 보관 위치 / 이유 |
| --- | --- |
| 원본 `.7z` 24개 | `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis`에 보관. Git에는 입수 안내와 해시만 올린다. |
| 추출 XML | `C:\BigData\R1_Work\xml\`에 보관. 실제 입력이다. |
| TSV, Spark 로그, PID/lock/state, 실패 시도 기록 | 기존 VM 실행 폴더에 보관. 완료 데이터와 세부 증빙은 Release archive에 들어 있다. |
| `.vmx`, `.vmdk`, `.vmem`, 수업 VM 배포 이미지 | VM 파일로 보관한다. 재현 매뉴얼에 환경 변경만 기록한다. |
| 옛 `.7z` 직접 처리 실험, smoke/pilot ZIP 및 작업용 임시 파일 | 현재 작업 이력으로 보관. 이번 Git 소스는 검증된 원본/수정본과 전체 24사이트 진입점으로 고정한다. |
| `COPY_R1_TO_REPO.ps1`, 업로드 ZIP, `release_assets/` | `C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202`에 보관. Git 복사본 바깥의 업로드 보조 파일이다. |

따라서 실제 커밋 명령은 `git add -- source/r1_ingest data_acquisition/selected24` 한 가지다. 기존 `R1_Work` 전체나 VM 디렉터리를 `git add`하지 않는다.
