# R1 전체 24개 재현 — 빠른 실행 안내

**현재 다운로드 위치:** R1 폴더의 [실행 ZIP](../packages/R1_FULL24_REPRO_v1.zip)과 [체크섬](../packages/R1_FULL24_REPRO_v1.zip.sha256)을 사용합니다. GitHub Release 게시를 기다릴 필요가 없습니다. 팀원 전달용 짧은 절차는 [TEAMMATE_QUICKSTART_KO.md](TEAMMATE_QUICKSTART_KO.md)를 따릅니다.

## 1. 이미 완료한 현재 VM에서는

현재 `selected24_batch_v1`은 24개 사이트·72개 단위·24,897,500행을 처리하고 실제 데이터 묶음을 내보낸 실행이다. **발표자료를 만들기 위해 전체 파싱을 또 실행할 필요는 없다.** 아래의 새 실행 명령은 원본 VM에서 재현할 때 사용하는 것이다.

이번 제출용 진입 스크립트는 기존 성공 엔진과 호스트 수정본을 그대로 사용한다. 새 Windows 진입 스크립트와 새 preflight의 실제 사용자 환경 실행은 별도 확인 항목이며, 로컬 검사로 VM 실행을 대신했다고 주장하지 않는다.

### 새 제출용 소스를 설치·확인하려면

1. 제공된 `R1_FULL24_REPRO_v1.zip`과 그 체크섬 파일을 `C:\BigData\R1_Work`에 저장한다.
2. 아래 PowerShell 블록으로 체크섬을 대조하고 **새 폴더**에 압축을 푼다. 이미 같은 재현본 폴더가 있다면 임의로 덮어쓰지 말고 사용 중인 버전을 확인한다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Zip = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1.zip'
    $r1Checksum = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1.zip.sha256'
    $r1Expected = ((Get-Content -LiteralPath $r1Checksum -Raw).Trim() -split '\s+')[0]
    if ($r1Expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'Invalid release checksum file.' }
    if ((Get-FileHash -LiteralPath $r1Zip -Algorithm SHA256).Hash -ine $r1Expected) {
        throw 'R1_RELEASE_HASH_MISMATCH'
    }
    if (Test-Path -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1') {
        throw 'Reproduction release folder already exists; do not overwrite it.'
    }
    Unblock-File -LiteralPath $r1Zip
    Expand-Archive -LiteralPath $r1Zip -DestinationPath 'C:\BigData\R1_Work'
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
    Get-ChildItem -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1' -Filter '*.ps1' -Recurse |
        Unblock-File
    & 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\INSTALL_SOURCE.ps1'
}
```

`R1_FULL24_SOURCE_INSTALL=PASS`가 나오면 기존 원본 코드 31개와 수정본 2개의 바이트가 맞는 상태다. 설치기는 기존 배치 폴더가 있으면 동일성만 확인하며, 다른 파일이면 덮어쓰지 않고 멈춘다. 호스트 입력·VM 실행·기존 HDFS 데이터는 이 설치 단계에서 처리하지 않는다. 조직의 PowerShell 정책이 막으면 정책을 우회하지 않고 원인을 확인한다.

3. VM의 `training` 터미널에서 새 제출용 진입점의 사전 검사를 실행할 수 있다.

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/CHECK_FULL24.sh
```

기대 출력:

```text
R1_FULL24_PREFLIGHT=PASS
R1_FULL24_DATA_RUN=NOT_RUN
R1_FULL24_PREFLIGHT_RECEIPT=/home/training/r1_full24_preflight_.../PREFLIGHT_RESULT.json
```

이 검사는 기본 환경, 코드 해시, 24개 계획, HDFS 준비 상태, 작은 격리 테스트를 확인한다. 실제 데이터 큐나 Spark 작업은 시작하지 않는다. 새 진단 폴더와 테스트용 임시 파일을 만들지만 기존 실행 폴더·HDFS 데이터를 바꾸지 않는다. `PASS`는 사전 검사 통과이며 새로운 24개 파싱 완료를 의미하지 않는다.

현재 파싱 결과를 발표용으로 보여줄 때는 기존 실행의 상태를 확인한다.

```bash
bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/STATUS_REMAINING.sh
cat "$HOME/r1_clean_runs/selected24_batch_v1/BATCH_RESULT.json"
sha256sum "$HOME/r1_clean_runs/selected24_batch_v1/delivery.tar.gz"
```

현재 완료 파일의 해시:

```text
ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c
```

R2 등록·조회, R3/R4 결과 연결, 발표 녹화는 각 단계의 별도 증거가 필요하다. 이 소스 패키지가 그것들을 실행하지 않는다.

## 2. 원본 VM에서 전체 24개를 새로 재현할 때

1. 수업에서 배포한 원본 CDH 5.4.3a VMware 이미지를 새 폴더에 푼다. 수정한 기존 VMDK를 복사하지 않는다.
2. VM 메모리를 6144 MiB로 설정한다. 관측된 성공 환경은 1 vCPU와 기본 디스크였다. VM에 패키지·프로그램을 설치하지 않는다.
3. Windows 원본 `.7z` 24개를 `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis`에 준비한다. 파일명·크기·해시는 `DATA_ACQUISITION.md`와 원본 manifest를 따른다.
4. Windows `C:\BigData\R1_Work`를 VMware에서 정확히 `R1_Work`라는 이름으로 공유한다. VM에서는 `/mnt/hgfs/R1_Work`로 보여야 한다. 처리 중에는 읽기 전용 공유도 가능하다.
5. 위 §1의 설치와 `CHECK_FULL24.sh`를 실행한다. 자세한 환경 확인·공간·절전 설정은 영어 매뉴얼을 따른다.
6. **Windows PowerShell**에서 전체 24개 입력 준비를 실행한다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
& 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\PREPARE_FULL24.ps1'
```

`R1_HOST_BATCH_STARTED=24_SITES`, `R1_HOST_SCOPE=all24`를 확인한다. 호스트는 Windows 기본 `tar.exe`로 XML만 그대로 추출한다. 이 창을 열어 둔다.

7. **VM 터미널**에서 전체 큐를 시작한다. Windows 입력 준비가 끝날 때까지 기다리지 않고 시작할 수 있다.

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/START_FULL24.sh
```

새 실행 위치는 `/home/training/r1_clean_runs/full24_fresh_v1`이다. Crafts·Unix 파일럿 기록은 필요하지 않다. 기존 `selected24_batch_v1`과 다른 위치다. 두 큐를 동시에 실행하지 않는다.

8. 진행 확인:

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/STATUS_FULL24.sh
```

최종적으로 `R1_BATCH_STATE=COMPLETE`, `R1_BATCH_COMPLETED_SITE_COUNT=24`, `R1_BATCH_COMPLETED_UNITS=72`와 `BATCH_RESULT.json`의 `result=PASS`를 확인한다. 완료 후 `R1_BATCH_PROCESS_ALIVE=NO`는 정상이다.

9. 중단되었으면 원인을 확인한 뒤 **같은 호스트 준비 명령과 같은 VM 시작 명령**으로 재개한다. 완료 단위는 기록과 파일을 확인해 재사용한다. XML의 임의 바이트 위치부터 이어 읽는 방식은 아니다. 실패 임시 파일을 자동 삭제하지 않는다.
10. 최종 결과는 `full24_fresh_v1/delivery.tar.gz`이다. 영어 매뉴얼 §9대로 Windows로 복사하고 새 실행의 `BATCH_RESULT.json`에 적힌 해시와 대조한다. **새 실행 파일의 해시를 위의 현재 실행 해시와 같아야 한다고 가정하지 않는다.** 타임스탬프·실행 식별자 등이 달라진다.

새 통합 경로를 따라 처음부터 끝까지 재현한 기록은 아직 없다. 이번 제출 패키지는 이를 수행할 명령과 기준을 제공한다. 기존 실제 성공 이력은 두 파일럿 + 나머지 22개 실행이며, 해당 구분을 매뉴얼·발표에서 유지한다.
