# R1 파서 — 팀원용 빠른 실행

이 ZIP에는 **24개 사이트 전체용 코드와 필요한 원본 코드 payload가 모두 포함**되어 있습니다. 실행 대상은 수업의 기본 **CDH 5.4.3a / CentOS 6.6 VM**입니다. 새 VM 프로그램이나 패키지는 설치하지 않습니다.

**별도 준비물:** 원본 VM과 선택된 24개 사이트의 2024-04-02 `.7z` 원본 파일입니다. 데이터 파일은 코드 ZIP에 들어 있지 않습니다. 원본 목록과 해시는 ZIP 안의 `DATA_ACQUISITION.md` / `SOURCE_ARCHIVES.json`에 있습니다.

## 1. 경로 준비

| 항목 | 정확한 위치 / 조건 |
| --- | --- |
| Windows 공유 폴더 | `C:\BigData\R1_Work` |
| VMware 공유 이름 | `R1_Work` — 대소문자 그대로 |
| VM에서 보이는 경로 | `/mnt/hgfs/R1_Work` |
| 원본 `.7z` 24개 | `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis` |
| 메모리 / 공간 | VM RAM 6144 MiB, VM 홈 파일시스템 여유 4 GiB 이상, 호스트는 원본 준비 후 약 30 GiB 여유 권장 (사이트 추출 시작 기준 20 GiB) |

진행 중에는 Windows PowerShell 창과 VM을 켜 두고 호스트 절전·재부팅을 피합니다. 기존 완료 실행을 다시 확인하려는 경우에는 새 파싱을 시작할 필요가 없습니다.

## 2. Windows PowerShell — ZIP을 풀고 코드 준비

`R1_FULL24_REPRO_v1.zip`을 `C:\BigData\R1_Work`에 놓고 아래를 실행합니다. `INSTALL_SOURCE.ps1`은 포함된 **소스 파일만** 공유 폴더에 풀어 놓습니다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Zip = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1.zip'
    $r1Expected = '9237ce9f42115e011aa5a8e006705ce21ac22a6d897638ebae3a3736e9ba4216'
    if ((Get-FileHash -LiteralPath $r1Zip -Algorithm SHA256).Hash -ine $r1Expected) {
        throw 'R1_RELEASE_HASH_MISMATCH'
    }
    if (Test-Path -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1') {
        throw 'Release folder already exists; check its version before reusing it.'
    }
    Unblock-File -LiteralPath $r1Zip
    Expand-Archive -LiteralPath $r1Zip -DestinationPath 'C:\BigData\R1_Work'
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
    Get-ChildItem -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1' -Filter '*.ps1' -Recurse |
        Unblock-File
    & 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\INSTALL_SOURCE.ps1'
}
```

기대 출력: `R1_FULL24_SOURCE_INSTALL=PASS`. 기존 `R1_XML_BATCH_v1` 폴더의 코드가 다르면 설치기가 덮어쓰지 않고 중단하므로, 오류를 무시하거나 기존 폴더를 삭제하지 않습니다.

## 3. VM 터미널 — 사전 검사

`training` 사용자로 실행합니다.

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/CHECK_FULL24.sh
```

`R1_FULL24_PREFLIGHT=PASS`를 확인합니다. 함께 표시되는 `R1_FULL24_DATA_RUN=NOT_RUN`은 정상입니다. 아직 실제 데이터 파싱을 시작하지 않았다는 뜻입니다.

## 4. 호스트 입력 준비와 VM 파싱 시작

**Windows PowerShell:** 아래를 실행하고 창을 열어 둡니다. Windows 기본 `tar.exe`로 XML 파일만 추출하며, 파싱은 VM에서 실행합니다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
& 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\PREPARE_FULL24.ps1'
```

`R1_HOST_BATCH_STARTED=24_SITES`, `R1_HOST_SCOPE=all24`를 확인합니다.

**VM 터미널:** 호스트 준비가 끝나기 전에도 시작할 수 있습니다. 입력이 아직 없으면 VM 큐가 기다립니다.

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/START_FULL24.sh
```

이 경로는 처음부터 **24개 전체**를 처리하며 Crafts·Unix 파일럿 기록이 필요하지 않습니다. `START_REMAINING.sh`를 대신 실행하지 않습니다. 동시에 두 큐를 돌리지 않습니다.

## 5. 진행 확인·완료·재개

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/STATUS_FULL24.sh
cat "$HOME/r1_clean_runs/full24_fresh_v1/BATCH_RESULT.json"
```

`BATCH_RESULT.json`은 성공적으로 완료된 뒤 확인합니다. 완료 기준은 `R1_BATCH_STATE=COMPLETE`, 사이트 **24**, 단위 **72**, `BATCH_RESULT.json`의 `result=PASS`입니다. 기대 합계는 **24,897,500행 / Parquet 파일 959개**입니다. 완료 후 `R1_BATCH_PROCESS_ALIVE=NO`는 정상입니다.

중단됐다면 원인을 확인한 뒤 **4번의 같은 호스트 준비 명령과 VM 시작 명령**으로 재개합니다. 기존 실행 폴더를 삭제하지 않습니다. 완료 자료는 검증 후 재사용하며, 불완전 XML 작업은 해당 테이블을 다시 읽을 수 있습니다.

## 6. 완성된 결과를 공유 폴더로 복사

공유 폴더가 읽기 전용이면 VMware 설정에서 해당 공유의 읽기 전용을 해제한 다음, VM에서 실행합니다.

```bash
(
    set -eu
    r1_run="$HOME/r1_clean_runs/full24_fresh_v1"
    r1_out=$(mktemp -d /mnt/hgfs/R1_Work/R1_FULL24_RESULT_XXXXXX)
    r1_expected=$(/usr/local/bin/python2.7 -c 'import json,sys; print(json.load(open(sys.argv[1]))["delivery_archive_sha256"])' "$r1_run/BATCH_RESULT.json")
    cp "$r1_run/delivery.tar.gz" "$r1_out/delivery.tar.gz"
    cp "$r1_run/BATCH_RESULT.json" "$r1_out/BATCH_RESULT.json"
    cp "$r1_run/COVERAGE72.json" "$r1_out/COVERAGE72.json"
    printf '%s  %s\n' "$r1_expected" "$r1_out/delivery.tar.gz" | sha256sum -c -
    printf 'R1_RESULT_DIRECTORY=%s\n' "$r1_out"
)
```

Windows의 `C:\BigData\R1_Work\R1_FULL24_RESULT_<suffix>`에 전달용 데이터와 결과·범위 영수증이 생깁니다. 새 실행의 해시는 해당 `BATCH_RESULT.json`과 비교합니다. 이전 완료본의 해시와 같을 필요는 없습니다. 전체 로그·증거 보관은 ZIP 안의 영어 매뉴얼 §9를 따릅니다.

**검증 범위:** 기존 엔진은 실제 VM에서 두 파일럿 + 나머지 22개로 전체 24개 완료한 기록이 있습니다. 제공하는 통합 full24 진입점은 소스·체크섬·격리 테스트를 확인했으며, 새 Windows/VM에서 이 진입점을 처음부터 끝까지 실행한 기록은 아직 없습니다. R2 등록과 R3/R4 분석·웹 실행은 이 파서가 수행하는 범위에 포함되지 않습니다.
