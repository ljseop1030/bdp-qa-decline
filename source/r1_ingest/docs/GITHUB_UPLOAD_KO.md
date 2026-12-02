# R1 GitHub 업로드 — 클론부터 Release까지

대상: `https://github.com/ljseop1030/bdp-qa-decline`

작성 기준일: 2026-12-02

실행 환경: **Windows PowerShell 5.1 이상, Windows 호스트에 설치한 Git**. VM 터미널에서 아래 PowerShell 명령을 실행하지 않는다.

이 묶음에는 커밋할 소스·문서·증빙이 모두 배치되어 있다. 기존 완료 VM의 파싱을 다시 실행할 필요가 없다. 실제 데이터 `delivery.tar.gz`는 별도 Release 첨부 파일이다.

## 0. 작업 위치와 다운로드

| 용도 | Windows 위치 |
| --- | --- |
| 이 ZIP을 다운로드할 위치 | `%USERPROFILE%\Downloads\R1_GITHUB_UPLOAD_20261202.zip` |
| ZIP을 풀 부모 폴더 | `C:\BigData\R1_GitHub_Upload` |
| 압축 해제 후 도구 폴더 | `C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202` |
| 새 Git 복사본 | `C:\BigData\Git\bdp-qa-decline` |
| 기존 VM 공유 작업 폴더 | `C:\BigData\R1_Work` |

채팅에서 제공한 `R1_GITHUB_UPLOAD_20261202.zip`과 `.zip.sha256`을 다운로드 폴더에 저장한다. 이미 같은 이름이 있으면 브라우저가 `(1)`을 붙였는지 확인한다. 아래 명령은 정확한 원래 이름을 사용한다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Zip = Join-Path $env:USERPROFILE 'Downloads\R1_GITHUB_UPLOAD_20261202.zip'
    $r1HashFile = $r1Zip + '.sha256'
    $r1Expected = ((Get-Content -LiteralPath $r1HashFile -Raw -Encoding ASCII).Trim() -split '\s+')[0]
    if ($r1Expected -notmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid ZIP checksum file.' }
    if ((Get-FileHash -LiteralPath $r1Zip -Algorithm SHA256).Hash -ine $r1Expected) {
        throw 'Upload ZIP hash mismatch.'
    }
    $r1Parent = 'C:\BigData\R1_GitHub_Upload'
    $r1Kit = Join-Path $r1Parent 'R1_GITHUB_UPLOAD_20261202'
    if (Test-Path -LiteralPath $r1Kit) { throw 'Upload kit already exists. Use the resume section; do not overwrite it.' }
    New-Item -ItemType Directory -Force -Path $r1Parent | Out-Null
    Unblock-File -LiteralPath $r1Zip
    Expand-Archive -LiteralPath $r1Zip -DestinationPath $r1Parent
    Write-Output ('R1_UPLOAD_KIT=' + $r1Kit)
}
```

파일 전달에서 채팅의 정확한 ZIP 해시를 직접 비교한 경우 위 `.sha256` 비교는 같은 확인이다. 이 ZIP 안의 `release_assets/`에는 실제 결과 archive를 제외한 Release 파일이 준비되어 있다.

## 1. Git 설치 확인과 저장소 클론

```powershell
git --version
```

`git version ...`이 나오면 계속한다. 명령을 찾지 못하면 [공식 Git for Windows](https://git-scm.com/install/windows)를 **Windows 호스트**에 설치하고 PowerShell을 새로 연다. 수업 VM에 Git이나 다른 패키지를 설치하는 단계가 아니다.

아래 블록은 새 폴더가 필요하다. 이전에 같은 경로로 클론했다면 덮어쓰지 말고 맨 아래 재개 안내를 따른다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Repo = 'C:\BigData\Git\bdp-qa-decline'
    if (Test-Path -LiteralPath $r1Repo) { throw 'Clone folder already exists. See the resume section.' }
    New-Item -ItemType Directory -Force -Path 'C:\BigData\Git' | Out-Null
    git clone 'https://github.com/ljseop1030/bdp-qa-decline.git' $r1Repo
    if ($LASTEXITCODE -ne 0) { throw 'git clone failed.' }
    Set-Location -LiteralPath $r1Repo
    git checkout -b 'r1/clean-vm-repro-20261202'
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the R1 branch.' }
    git remote -v
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the remote.' }
    git status --short --branch
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect Git status.' }
}
```

기대 결과: origin이 `ljseop1030/bdp-qa-decline`이고 현재 브랜치가 `r1/clean-vm-repro-20261202`이다. 이 단계는 GitHub에 파일을 올리지 않는다.

## 2. 제공된 자료를 정확한 두 폴더에 복사

아래 실행 정책은 현재 PowerShell 창에만 적용된다. 조직 정책이 이보다 우선해서 막으면 `Get-ExecutionPolicy -List`의 결과를 확인한다. 조직 정책을 변경하거나 우회하지 않는다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Kit = 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202'
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
    Get-ChildItem -LiteralPath $r1Kit -Recurse -Filter '*.ps1' -File | Unblock-File
    & (Join-Path $r1Kit 'COPY_R1_TO_REPO.ps1') -RepoPath 'C:\BigData\Git\bdp-qa-decline'
}
```

기대 출력에 `R1_GIT_COPY=PASS`와 `R1_GIT_PACKAGE=PASS`가 있어야 한다. 도구는 모든 제공 파일의 SHA-256을 확인하고, 아래 두 위치만 복사한다.

- `source/r1_ingest/`
- `data_acquisition/selected24/`

동일한 파일이 이미 있으면 그대로 두고 누락 파일만 복사한다. 다른 내용의 파일이나 예상 밖의 파일이 있으면 덮어쓰지 않고 경로를 표시한다. Git add/commit/push와 VM 파싱은 실행하지 않는다.

자료의 상세 대응은 [FILE_PLACEMENT_KO.md](FILE_PLACEMENT_KO.md)를 참고한다. `.gitattributes`도 이 단계에서 들어가므로 원본 코드의 CRLF와 해시를 유지한다. 설정을 추가하기 전에 파일을 먼저 `git add`하지 않는다.

## 3. 두 폴더만 stage하고 바이트 검증

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Repo = 'C:\BigData\Git\bdp-qa-decline'
    Set-Location -LiteralPath $r1Repo
    git add -- source/r1_ingest data_acquisition/selected24
    if ($LASTEXITCODE -ne 0) { throw 'git add failed.' }
    & (Join-Path $r1Repo 'source\r1_ingest\tools\VERIFY_GIT_PACKAGE.ps1') -RepoPath $r1Repo -CheckIndex
    if (-not $?) { throw 'R1 package verification failed.' }
    git diff --cached --stat
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged changes.' }
    git diff --cached --name-only
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged paths.' }
}
```

기대 출력:

```text
R1_GIT_FILES_SHA256=PASS files=...
R1_GIT_INDEX_BYTES=PASS files=...
R1_GIT_STAGED_SCOPE=PASS
R1_GIT_PACKAGE=PASS
```

실제 개수는 출력된 값을 사용한다. 검증기는 원본 SHA-256과 staged Git blob의 바이트 일치, 커밋 범위를 확인한다. staged 경로는 위 두 폴더로만 시작해야 한다. `.zip`, `.tar.gz`, `.7z`, 실제 `.xml`/`.tsv`/`.parquet`, VM 디스크는 들어가지 않는다.

`git add .` 또는 `git add -f`는 필요하지 않다. 동결 소스에는 원래 CRLF·공백이 있으므로 자동 포맷팅이나 `git add --renormalize`도 하지 않는다.

## 4. commit과 push

다음 블록은 기존 Git 작성자 설정을 사용한다. 설정이 없을 때만 이름과 이메일을 묻고 이 저장소에만 저장한다. 이메일에는 본인의 GitHub에 등록한 주소 또는 GitHub Settings > Emails에 표시되는 본인 noreply 주소를 입력한다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Repo = 'C:\BigData\Git\bdp-qa-decline'
    Set-Location -LiteralPath $r1Repo
    $r1Name = git config --get user.name
    if ([string]::IsNullOrWhiteSpace([string]$r1Name)) {
        $r1Name = Read-Host 'Git author name'
        if ([string]::IsNullOrWhiteSpace($r1Name)) { throw 'Author name is required.' }
        git config --local user.name $r1Name
        if ($LASTEXITCODE -ne 0) { throw 'Could not set repository author name.' }
    }
    $r1Email = git config --get user.email
    if ([string]::IsNullOrWhiteSpace([string]$r1Email)) {
        $r1Email = Read-Host 'Your GitHub commit email or your GitHub noreply email'
        if ([string]::IsNullOrWhiteSpace($r1Email)) { throw 'Author email is required.' }
        git config --local user.email $r1Email
        if ($LASTEXITCODE -ne 0) { throw 'Could not set repository author email.' }
    }
    & (Join-Path $r1Repo 'source\r1_ingest\tools\VERIFY_GIT_PACKAGE.ps1') -RepoPath $r1Repo -CheckIndex
    if (-not $?) { throw 'R1 package verification failed.' }
    git commit -m 'Add R1 clean-VM full24 reproduction sources and evidence'
    if ($LASTEXITCODE -ne 0) { throw 'git commit failed. If already committed, use the resume section.' }
    git push -u origin 'r1/clean-vm-repro-20261202'
    if ($LASTEXITCODE -ne 0) { throw 'git push failed; the local commit remains saved.' }
    git status --short --branch
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect final Git status.' }
}
```

Git Credential Manager가 로그인 창을 띄우면 팀 저장소에 쓰기 권한이 있는 GitHub 계정으로 로그인한다. 토큰·비밀번호를 문서나 저장소에 넣지 않는다. 이 push는 R1 작업 브랜치에 올린다.

## 5. Pull request 만들기

아래 블록은 PR 본문을 클립보드에 복사하고 비교 페이지를 연다. 실제 PR 작성 버튼은 페이지에서 누른다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Kit = 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202'
    Get-Content -LiteralPath (Join-Path $r1Kit 'PR_BODY_EN.md') -Raw -Encoding UTF8 | Set-Clipboard
    Start-Process 'https://github.com/ljseop1030/bdp-qa-decline/compare/main...r1/clean-vm-repro-20261202?expand=1'
}
```

| 항목 | 입력값 |
| --- | --- |
| base | `main` |
| compare | `r1/clean-vm-repro-20261202` |
| 제목 | `Add R1 clean-VM full24 reproduction sources and evidence` |
| 본문 | 방금 복사된 내용을 붙여넣기 |

Files changed에서 R1의 두 폴더만 추가되는지 확인하고 Create pull request를 누른다. 팀의 방식에 맞춰 merge한다. 다음 Release를 `main`에 연결하려면 이 PR이 먼저 merge되어 있어야 한다.

## 6. 실제 결과 파일을 Release 폴더에 모으기

`delivery.tar.gz`는 이미 완료한 VM 결과이다. 채팅에 다시 제공한 동일 archive를 `%USERPROFILE%\Downloads\delivery.tar.gz`로 다운로드하면 VM을 조작하지 않고 진행할 수 있다. 이미 Windows에 같은 파일을 복사해 두었다면 그 경로를 `-DeliveryArchive`에 넣으면 된다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Kit = 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202'
    $r1Delivery = Join-Path $env:USERPROFILE 'Downloads\delivery.tar.gz'
    & (Join-Path $r1Kit 'PREPARE_RELEASE_FILES.ps1') -DeliveryArchive $r1Delivery
    if (-not $?) { throw 'Release asset verification failed.' }
    Get-ChildItem -LiteralPath (Join-Path $r1Kit 'release_assets') -File | Select-Object Name, Length
}
```

기대 출력: `R1_RELEASE_FILES=PASS`.

VM에서 직접 복사해야 하는 경우에만 아래 **VM Bash** 블록을 사용한다. 공유 폴더가 쓰기 가능해야 한다. 같은 이름의 다른 결과가 있으면 멈춘다.

```bash
(
  set -e
  r1_src="$HOME/r1_clean_runs/selected24_batch_v1/delivery.tar.gz"
  r1_dst="/mnt/hgfs/R1_Work/delivery.tar.gz"
  r1_expected="ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c"
  test "$(sha256sum "$r1_src" | cut -d ' ' -f 1)" = "$r1_expected"
  if [ -e "$r1_dst" ]; then
    test "$(sha256sum "$r1_dst" | cut -d ' ' -f 1)" = "$r1_expected"
  else
    cp "$r1_src" "$r1_dst"
  fi
  test "$(sha256sum "$r1_dst" | cut -d ' ' -f 1)" = "$r1_expected"
  printf 'R1_RESULT_TRANSFER=PASS\n'
)
```

이 경우 Windows에서는 `-DeliveryArchive 'C:\BigData\R1_Work\delivery.tar.gz'`로 준비 도구를 실행한다. 새 데이터 실행은 없다.

## 7. GitHub Release에 결과와 실행 ZIP 첨부

먼저 PR이 `main`에 들어왔는지 아래 블록으로 확인한다. 같은 변경 내용인지 확인하고 `main`의 정확한 커밋을 출력한다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Repo = 'C:\BigData\Git\bdp-qa-decline'
    Set-Location -LiteralPath $r1Repo
    git fetch origin
    if ($LASTEXITCODE -ne 0) { throw 'git fetch failed.' }
    git cat-file -e 'origin/main:source/r1_ingest/GIT_FILE_MANIFEST.json'
    if ($LASTEXITCODE -ne 0) { throw 'The R1 source PR is not in main yet.' }
    git diff --quiet origin/main -- source/r1_ingest data_acquisition/selected24
    if ($LASTEXITCODE -ne 0) { throw 'The R1 files in main differ. Review before selecting a release target.' }
    git rev-parse origin/main
    if ($LASTEXITCODE -ne 0) { throw 'Could not resolve main.' }
    $r1Kit = 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202'
    Get-Content -LiteralPath (Join-Path $r1Kit 'RELEASE_NOTES_EN.md') -Raw -Encoding UTF8 | Set-Clipboard
    Start-Process 'https://github.com/ljseop1030/bdp-qa-decline/releases/new'
    Invoke-Item -LiteralPath (Join-Path $r1Kit 'release_assets')
}
```

GitHub 화면에서 입력한다.

| 항목 | 입력값 |
| --- | --- |
| 새 태그 | `r1-clean-vm-selected24-20261202` |
| Target | R1 PR이 들어간 `main` |
| Release title | `R1 clean-VM selected24 — reproducible source and data` |
| 설명 | 클립보드의 `RELEASE_NOTES_EN.md` 내용 |
| 첨부 파일 | 열린 `release_assets` 폴더의 아래 6개 파일 |

첨부할 6개:

1. `R1_FULL24_REPRO_v1.zip`
2. `R1_FULL24_REPRO_v1.zip.sha256`
3. `delivery.tar.gz`
4. `R1_FINAL_MATERIALS_20261130.zip`
5. `R1_FINAL_MATERIALS_20261130.zip.sha256`
6. `RELEASE_SHA256SUMS.txt`

첨부 업로드가 끝난 뒤 내용을 확인하고 Publish release를 누른다. GitHub가 자동으로 덧붙이는 Source code ZIP은 위 6개 사용자 첨부 파일과 별개다. 기존 `r1-data-selected24-20261128` Release는 그대로 둔다.

### GitHub CLI가 이미 있는 경우의 대체 명령

`gh`를 추가 설치할 필요는 없다. 이미 사용 중이면 위 웹 업로드 대신 아래 명령으로 동일한 파일을 Draft Release에 올릴 수 있다. 앞 단계의 결과 파일 준비와 PR merge는 먼저 끝내야 한다.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Use the browser release steps; gh is not installed.' }
    $r1Repo = 'C:\BigData\Git\bdp-qa-decline'
    $r1Kit = 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202'
    Set-Location -LiteralPath $r1Repo
    git fetch origin
    if ($LASTEXITCODE -ne 0) { throw 'git fetch failed.' }
    git cat-file -e 'origin/main:source/r1_ingest/GIT_FILE_MANIFEST.json'
    if ($LASTEXITCODE -ne 0) { throw 'R1 is not in main yet.' }
    git diff --quiet origin/main -- source/r1_ingest data_acquisition/selected24
    if ($LASTEXITCODE -ne 0) { throw 'R1 files differ from main.' }
    $r1Target = git rev-parse origin/main
    if ($LASTEXITCODE -ne 0) { throw 'Could not resolve main.' }
    & (Join-Path $r1Kit 'PREPARE_RELEASE_FILES.ps1') -DeliveryArchive (Join-Path $r1Kit 'release_assets\delivery.tar.gz')
    if (-not $?) { throw 'Asset verification failed.' }
    $r1Names = @('R1_FULL24_REPRO_v1.zip', 'R1_FULL24_REPRO_v1.zip.sha256', 'delivery.tar.gz',
        'R1_FINAL_MATERIALS_20261130.zip', 'R1_FINAL_MATERIALS_20261130.zip.sha256', 'RELEASE_SHA256SUMS.txt')
    $r1Assets = @($r1Names | ForEach-Object { Join-Path (Join-Path $r1Kit 'release_assets') $_ })
    gh release create 'r1-clean-vm-selected24-20261202' @r1Assets --repo 'ljseop1030/bdp-qa-decline' --target $r1Target --draft --title 'R1 clean-VM selected24 - reproducible source and data' --notes-file (Join-Path $r1Kit 'RELEASE_NOTES_EN.md')
    if ($LASTEXITCODE -ne 0) { throw 'Release creation/upload failed. Inspect any existing draft before retrying.' }
    gh release view 'r1-clean-vm-selected24-20261202' --repo 'ljseop1030/bdp-qa-decline' --web
    if ($LASTEXITCODE -ne 0) { throw 'Could not open the draft.' }
}
```

Draft 화면에서 파일 6개를 확인한 다음 게시한다. 커맨드로 게시하려면:

```powershell
gh release edit 'r1-clean-vm-selected24-20261202' --repo 'ljseop1030/bdp-qa-decline' --draft=false
if ($LASTEXITCODE -ne 0) { throw 'Release publication failed.' }
```

## 8. 완료 기준

- GitHub `main`에 `source/r1_ingest/README.md`와 `data_acquisition/selected24/README.md`가 보인다.
- R1 PR의 변경 경로는 지정한 두 폴더다.
- 새 Release에 실행 ZIP·실제 결과·발표자료 묶음과 체크섬이 보인다.
- 저장소에 원천 데이터나 VM 디스크가 커밋되지 않았다.
- `delivery.tar.gz`의 SHA-256은 `ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c`이다.

새 full24 진입점의 실제 Windows/VM 통합 재실행 상태와 R2 재등록 상태는 별도로 기록한다. 이번 GitHub 업로드 성공은 그 실행들이 새로 수행되었다는 뜻이 아니다.

## 중간에 끊겼을 때

PowerShell을 새로 열었다면 이 도구를 실행하기 전에 현재 창의 실행 정책과 파일 허용을 다시 적용한다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
Get-ChildItem -LiteralPath 'C:\BigData\R1_GitHub_Upload\R1_GITHUB_UPLOAD_20261202' -Recurse -Filter '*.ps1' -File | Unblock-File
Set-Location -LiteralPath 'C:\BigData\Git\bdp-qa-decline'
git status --short --branch
git log -1 --oneline
```

- ZIP 폴더만 이미 있다: 다시 풀지 않고 1단계부터 진행한다.
- 클론만 끝났고 `main`에 있다: 1단계의 `git checkout -b ...`부터 진행한다.
- R1 브랜치에서 일부 파일 복사가 끝났다: 2단계를 다시 실행한다. 동일한 파일은 유지한다.
- stage까지만 끝났다: 3단계 검증 뒤 4단계로 진행한다.
- commit 성공 뒤 push만 실패했다: 같은 commit을 다시 만들 필요가 없다. `git push -u origin r1/clean-vm-repro-20261202`만 다시 실행한다.
- 업로드 중 Release 생성이 실패했다: Releases에서 이미 생긴 Draft와 첨부 파일을 먼저 확인한다. 태그나 기존 Release를 삭제해 재시도하지 않는다.
- `Different destination file`, `SHA256 mismatch`, `INDEX` 오류: 표시된 경로를 확인한다. 기존 동결 파일을 자동 포맷하거나 다른 ZIP으로 덮어쓰지 않는다.

## 이 묶음의 검증 범위

원본 payload/hostfix 해시와 Git stage·checkout 바이트 보존을 점검했다. Windows PowerShell 실행기는 이 준비 환경에 없으므로 새 업로드 보조 스크립트의 Windows 실기동을 완료했다고 기록하지 않는다. 실제 사용자 환경에서는 2~3단계의 출력으로 복사와 staged bytes를 확인한다. 검증기가 실패하면 commit 전에 멈춘다.

공식 Git/GitHub/PowerShell 근거는 [참고 문서](REFERENCES.md)에 정리했다.
