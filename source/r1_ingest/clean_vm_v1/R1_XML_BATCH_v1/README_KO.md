# R1 XML Batch v1 — 남은 22개 사이트 실행

이 묶음은 실제 새 CDH 5.4.3 VM에서 완료된 Crafts v2와 Unix scale v1 결과를 이어서 사용한다. Windows는 원본 7z의 Posts.xml, Users.xml, Votes.xml만 그대로 추출한다. XML 해석, 숫자 TSV 생성, Spark 처리, HDFS 저장, 검증 및 최종 데이터 묶음 생성은 모두 VM에서 실행한다.

## 1. 현재 확인된 상태와 이번 실행 범위

| 구분 | 사이트 | 테이블 단위 | 행 | 연도별 Parquet 파일 |
| --- | ---: | ---: | ---: | ---: |
| 사용자가 새 VM 완료 출력을 제공함 | Crafts + Unix, 2 | 6 | 4,350,663 | 76 |
| 이번에 새로 처리할 목표 | 22 | 66 | 20,546,837 | 883 |
| 전체 목표 | 24 | 72 | 24,897,500 | 959 |

Crafts/Unix의 COMPLETE는 사용자가 제공한 실제 실행 기록이다. 나머지 22개의 수치와 전체 합계는 고정된 EXPECTED72.reference.json에서 계산한 목표다. 이 ZIP 생성 시점에 남은 22개 VM 실행 또는 R2 등록이 완료되었다는 뜻이 아니다.

Unix 실제 기록: XML 1,432,080,229 bytes, 4,299,586행, Parquet 30,727,556 bytes, supervisor 마지막 실행 338.265초. 이 시간은 Windows 압축 해제 시간을 포함하지 않는다. 마지막 상태의 R1_SPARK_SECONDS=30.0은 마지막 Users 작업의 진행 표시다. 전체 처리 시간은 338.265초다.

## 2. 이번에 사용할 고정 경로

| 역할 | 경로 |
| --- | --- |
| Windows 원본 압축 파일 | C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis |
| Windows 작업 공유 폴더 | C:\BigData\R1_Work |
| 이 묶음의 Windows 폴더 | C:\BigData\R1_Work\R1_XML_BATCH_v1 |
| unchanged XML | C:\BigData\R1_Work\xml\사이트명 |
| VM 공유 폴더 | /mnt/hgfs/R1_Work |
| 새 batch 실행 기록 | /home/training/r1_clean_runs/selected24_batch_v1 |
| 보존할 기존 Crafts 결과 | /home/training/r1_clean_runs/crafts_pilot_v2 |
| 보존할 기존 Unix 결과 | /home/training/r1_clean_runs/unix_scale_v1 |

공유 폴더 이름은 대소문자를 구분한다. R1_Work가 맞다. VM에서 공유 폴더에 쓸 필요는 없다.

## 3. 실행: Windows 한 번, VM 한 번

### Windows PowerShell

ZIP을 C:\BigData\R1_Work\R1_XML_BATCH_v1.zip에 저장한다. 대화에 제공된 SHA-256과 ZIP의 Get-FileHash 결과를 비교한 다음 압축을 푼다. 처음 설치는 대상 R1_XML_BATCH_v1 폴더가 없는 상태에서 수행한다. 기존 실행 폴더를 덮어쓰지 않는다.

```powershell
Expand-Archive -LiteralPath 'C:\BigData\R1_Work\R1_XML_BATCH_v1.zip' -DestinationPath 'C:\BigData\R1_Work'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
Unblock-File -LiteralPath 'C:\BigData\R1_Work\R1_XML_BATCH_v1\PREPARE_REMAINING.ps1'
& 'C:\BigData\R1_Work\R1_XML_BATCH_v1\PREPARE_REMAINING.ps1'
```

RemoteSigned는 이 PowerShell 프로세스에만 적용한다. 조직 정책이 이를 막으면 우회하거나 MachinePolicy를 변경하지 말고 오류를 확인한다.

R1_HOST_BATCH_STARTED=22_SITES 이후 PowerShell은 입력을 계속 준비한다. R1_HOST_KEEP_THIS_POWERSHELL_OPEN=YES가 출력된다. 이 창을 열어 둔다. 완료될 때까지 기다리지 않고 바로 VM 명령을 실행할 수 있다.

### VM 터미널: training 계정

```bash
bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/START_REMAINING.sh
```

시작 명령은 기존 Crafts/Unix 완료 기록, 코드, 입력 경로와 공간을 확인하고 합성 자기 검증을 실제 VM의 기존 Python 2.7로 실행한다. 이후 백그라운드로 분리된다. 출력의 R1_BATCH_PROCESS_ALIVE=YES를 확인한다. 초기 상태는 RUNNING이고 phase는 WAITING_HOST_XML 또는 STARTING_SITE_WORKER/PROCESSING_SITE일 수 있다.

Windows가 아직 다음 사이트 XML을 준비 중이면 WAITING_HOST_XML은 정상이다. Physics부터 원본 압축 크기가 큰 순서로 처리한다. 각 사이트는 Votes → Posts → Users 순서다.

## 4. 자리 비우기 전

전원을 연결하고 Windows와 VM을 켜 둔다. 노트북 덮개를 열어 두고 VMware의 Suspend/Power Off를 사용하지 않는다. 화면만 꺼지는 것은 처리 중단 사유가 아니다. 자동 절전/최대 절전 해제는 이전 Unix 실행 준비에서 설정한 AC 설정을 유지한다. 작업 후에는 저장한 power_before_unix_*.txt에 따라 원래 설정으로 복원한다. 이전 값이 기록되지 않았다면 임의의 값을 복원값으로 주장하지 않는다.

이 프로그램은 재부팅 후 자동 시작 서비스를 설치하지 않는다. 정전, Windows 재부팅, VM 종료가 발생하면 동일한 시작 명령을 다시 실행한다. 대화 세션이 대신 사용자의 컴퓨터를 상시 감시하는 구조가 아니다.

## 5. 진행 상태 확인

```bash
bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/STATUS_REMAINING.sh
```

| 출력 | 의미 |
| --- | --- |
| R1_BATCH_STATE=RUNNING | 큐가 진행 중 |
| R1_BATCH_PHASE=WAITING_HOST_XML | 해당 사이트의 완성된 입력 디렉토리를 기다림 |
| R1_BATCH_PHASE=PROCESSING_SITE | 해당 사이트를 VM에서 처리/검증 중 |
| R1_BATCH_COMPLETED_UNITS | 세 테이블이 모두 검증된 사이트들의 누적 테이블 수; 기존 6개 포함 |
| R1_BATCH_ACTIVE_COMPLETED_UNITS | 현재 사이트 안에서 완료된 테이블 수; 위 누적 수와 별도 |
| R1_BATCH_PHASE=EXPORTING_AND_CHECKING_R2_DATA | 72개 완료 후 현재 HDFS 확인 및 실제 파일 묶음 생성 |
| R1_BATCH_STATE=COMPLETE | 전체 72개 기록 확인과 최종 내보내기 성공 |
| R1_BATCH_STATE=STOPPED_REVIEW_REQUIRED | 오류 보존 후 중단; 로그 확인 필요 |

완료 시 PROCESS_ALIVE=NO는 정상이다. 실패 상태에서 이 값이 NO라고 해서 완료된 것은 아니다. 상태 조회는 저장된 상태와 현재 프로세스 lock을 읽으며 전체 HDFS를 매번 재검증하지 않는다.

## 6. 중단·재시작

Windows 준비가 중단되었다면 같은 PREPARE_REMAINING.ps1을 다시 실행한다. 기존 입력 XML은 크기/해시를 재확인해 재사용한다. 원본/기존 XML이 다르면 덮어쓰지 않는다. 실패한 .extracting_* 디렉토리는 진단을 위해 남는다.

VM에서는 같은 START_REMAINING.sh를 실행한다. 완료된 사이트는 증빙 확인 후 건너뛴다. 살아 있는 사이트 worker가 있으면 그 작업을 관찰한다. 이전 Spark writer만 살아 있으면 writer lock 해제를 기다려 중복 실행을 피한다. 중단된 테이블은 기존 엔진의 재시작 규칙을 따른다: 완료된 XML projection은 해시 확인 후 재사용하고, 불완전한 projection은 해당 테이블부터 다시 만든다. 이미 commit된 HDFS 단위는 검증 후 재사용할 수 있다. XML의 임의 바이트 위치부터 이어 읽는 기능은 없다.

사이트 안의 앞선 완료 테이블은 기존 엔진이 재검증할 수 있다. 기존 전체 완료 사이트를 새로 파싱하는 것과는 다르며, 기록의 reverified_existing_commit과 시간 범위가 이를 구분한다.

오류를 고치지 않고 무한 재시도하는 기능은 없다. 입력 내용이나 프로그램을 수정한 뒤 기존 run identity를 강제로 바꾸지 않는다. 이 묶음 자체가 바뀌면 새 버전과 별도 실행 디렉토리가 필요하다.

## 7. 공간과 실행 제한

| 위치/단계 | 제한 |
| --- | --- |
| Windows 새 사이트 압축 해제 시작 | 최소 20 GiB 여유 |
| Windows 추출 중 | 8 GiB reserve, 선택 XML 최대 12 GiB/사이트, 1,800초/사이트 |
| VM 새 batch 시작 | 최소 4 GiB 여유 |
| VM 각 Spark 처리 전 | 최소 2 GiB 여유 |
| VM 처리/내보내기 중 | 1 GiB 바닥 여유, 단계별 추가 필요 공간 확인 |
| Spark 테이블 실행 | 7,200초/호출; XML 시간 별도 |
| Windows 입력 대기 | 최대 8시간/사이트 |
| 최종 내보내기 | 최대 7,200초 |

이는 중단 기준이며 예상 크기나 완료 시간 보장이 아니다. 입력 XML은 Windows에 남고 숫자 TSV와 Parquet는 VM 디스크에 남는다. 실패 시 임시 파일을 자동 삭제하지 않는다. 반복 실패 후 재시도 전에는 남은 공간과 실패 원인을 확인한다.

## 8. 완료 산출물

```text
/home/training/r1_clean_runs/selected24_batch_v1/
  BATCH_RUN.json
  BATCH_STATE.json
  BATCH_RESULT.json
  COVERAGE72.json
  batch.log
  logs/
  sites/
  code/
  delivery/
    parquet/posts/site=.../year=.../part-....parquet
    parquet/users/site=.../year=.../part-....parquet
    parquet/votes/site=.../year=.../part-....parquet
    parquet/_status/<site>.<table>.json
    evidence/
    COVERAGE.json
    EXPECTED72.reference.json
    selected_sites.json
    EXPORT_RECEIPT.json
    SHA256SUMS.txt
  delivery.tar.gz
```

delivery.tar.gz에는 실제 Parquet 959개와 상태 JSON 72개가 포함되어야 한다. 코드 ZIP은 이 데이터를 미리 포함하지 않는다. 데이터 묶음은 사용자의 VM에서 실제 72개 처리/검증 후 생성된다. 보조 증빙은 table 디렉토리 밖에 둔다.

최종 exporter는 현재 HDFS의 파일 경로, footer, 길이, 타입, Snappy, 복제 수, block checksum, 상태와 provenance를 저장된 성공 기록과 비교한다. 복사 전후의 HDFS 비교, 복사된 파일 전체 SHA-256, tar.gz 내부 파일 재읽기도 수행한다. 원본 XML/TSV 전체의 의미 비교는 각 writer에서 이미 수행한 기록을 사용하며 exporter가 새로 반복했다고 주장하지 않는다.

상태 호환 버전은 R2 계약의 v0.4-rc1이다. 실제 producer는 r1-xml-clean-v1, writer revision은 r1-clean-writer-v2-partition-stats이며 코드 해시를 별도로 기록한다. /project 교체 및 R2 Hive/Impala 등록은 이 큐에 포함되지 않는다. R2 등록은 이 데이터 묶음이 완료된 다음 수행할 후속 단계다.

## 9. 코드 검증과 증거 범위

engine/는 실제 Unix 실행에서 통과한 10개 identity 파일을 그대로 포함한다. engine code SHA는 0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97이다. parser와 writer의 처리 규칙은 이번 묶음에서 변경하지 않았다.

새 큐와 exporter의 로컬 합성 테스트 47개는 준비 환경에서 통과했다. 배치/호스트 다중 사이트 흐름과 최종 exporter의 실제 Windows/VM 실행은 이 묶음 출시 시점에 아직 수행되지 않았다. 시작 시 VM Python 2.7 자기 검증을 다시 수행하고, 실제 처리 결과는 실행 로그/receipt가 결정한다. 상세 범위는 VALIDATION.md를 참조한다.

## 10. 처음부터 재현할 때

새 기본 VM에서 처음부터 24개를 재현하려면 REPRODUCE_DEFAULT_VM.md를 따른다. 현재 사용자는 기존 Crafts/Unix 완료 기록이 있으므로 START_REMAINING.sh를 사용한다. START_FULL24.sh는 별도 재현 용도다.
