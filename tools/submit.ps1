<#
    総合演習（No.4）の提出物を、1つのzipにまとめる

    EShop のフォルダを丸ごと（.git を含む）と、Claude Code の会話の記録（EShop で使った分のうち、
    04-01 の「No.4 開始」のコミットより後の部分）を、
    デスクトップの「<日時>.zip」にまとめる。提出に要るファイルがあるかも確かめる。
    コミットしていない変更（追跡していない新しいファイルを含む）があれば、zip を作らずに止める。
    No.4 で変えないはずの所（No.2 の要件整理・試験観点シートの No.3 までのクーポンの節（9章）・事業部の要望）が変わっていれば警告する。
    読み取りだけで、EShop の中のファイルは変えない。ネットワークにはつながない（アップロードはしない）。
    作った zip は、受講者が提出先の自分のフォルダへ、ブラウザでアップロードする。

    起動方法（EShop のフォルダを開いた VS Code のターミナルで、EShop のルートから。上から順に試す）

        1) 通常
           .\tools\submit.ps1

        2) 「このシステムではスクリプトの実行が無効になっている」と出る場合
           powershell -ExecutionPolicy Bypass -File .\tools\submit.ps1

        2でも同じエラーになる場合は、講師に申し出る。
#>

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

# 提出に要るファイル（EShop のルートからの相対パス）
$required = @(
    'docs/問い合わせ記録.md',
    'docs/要件整理-クーポン次の版.md',
    'docs/基本設計書.md',
    'docs/試験観点シート.md',
    'docs/セキュリティチェックシート.md',
    'CLAUDE.md'
)
# No.4 で作るテスト（04-04 の指定の名前）。別の名前で作っていても、配布の版に無いテストのファイルがあれば、それを出す
$expectedTest = 'backend/tests/integration/test_coupon_next.py'
# zip に入れないフォルダ（名前で判定する）とファイル（パターン）
$skipDirs  = @('.venv', 'venv', '__pycache__', '.pytest_cache', 'node_modules', '.mutmut-cache', 'htmlcov')
$skipFiles = @('*.db', '*.pyc', '.coverage')

# git は出力を UTF-8 で返すが、PowerShell は外部コマンドの出力を [Console]::OutputEncoding
# （日本語の Windows では Shift-JIS）で読むため、日本語のパスが化ける。
# git を呼ぶ間だけ UTF-8 にして、終わったら元に戻す。
function Invoke-GitUtf8 {
    $prevOutEnc = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        & git @args 2>$null
    }
    finally {
        [Console]::OutputEncoding = $prevOutEnc
    }
}

# 1. EShop のルートを確かめる
$root = "$(Invoke-GitUtf8 rev-parse --show-toplevel)".Trim()
if (-not $root -or -not (Test-Path (Join-Path $root 'backend'))) {
    Write-Host 'EShop のフォルダで実行してください（cd $HOME\ai-training\EShop）。' -ForegroundColor Red
    return
}
$root = (Resolve-Path $root).Path
Write-Host "EShop: $root"

# 2. コミットしていない変更が無いかを確かめる（追跡していない新しいファイルも含める）。
# あれば zip を作らずに止める。コミットはスクリプトではせず、受講者が行う
$dirty = @(Invoke-GitUtf8 -C $root -c core.quotepath=false status --porcelain --untracked-files=all)
if ($LASTEXITCODE -ne 0) {
    Write-Host 'git status が失敗した。zip は作っていない。講師に申し出てください。' -ForegroundColor Red
    return
}
if ($dirty.Count -gt 0) {
    Write-Host ''
    Write-Host "コミットしていない変更が $($dirty.Count) 件ある。zip は作っていない。" -ForegroundColor Red
    foreach ($l in ($dirty | Select-Object -First 10)) { Write-Host "  $l" -ForegroundColor Red }
    if ($dirty.Count -gt 10) { Write-Host "  …ほか $($dirty.Count - 10) 件" -ForegroundColor Red }
    Write-Host '04-05 の手順1のコミット（すべての変更をステージして、メッセージを「04-05 提出」にしてコミット）をしてから、もう一度実行してください。' -ForegroundColor Red
    return
}
Write-Host 'コミットしていない変更は無い。'

# 3. 提出に要るファイルを確かめる
Write-Host ''
Write-Host '--- 提出に要るファイル ---'
$missing = @()
foreach ($r in $required) {
    if (Test-Path -LiteralPath (Join-Path $root ($r -replace '/', '\'))) {
        Write-Host "  あり  $r"
    } else {
        Write-Host "  なし  $r" -ForegroundColor Yellow
        $missing += $r
    }
}

# No.4 で足したテストのファイル：backend/tests の下の test_*.py のうち、No.4 の開始時点に無かったもの。
# 開始時点は、配布の版（04-01 で取得した origin/no4-start）と「No.4 開始」のコミットの両方とする。
# No.3 で自分で作ったテスト（配布の版に無い名前のもの）は「No.4 開始」のコミットに残るので、これで除ける。名前を決め打ちしない
# 参照があるかを先に確かめる（無い参照を ls-tree に渡すと git が標準エラーに書き、PowerShell 5.1 では止まることがある）
$baseRefs = @(
    "$(Invoke-GitUtf8 -C $root rev-parse --verify --quiet 'refs/remotes/origin/no4-start')".Trim(),
    "$(Invoke-GitUtf8 -C $root log -1 --format=%H -E '--grep=^No\.4 (開始|start)$')".Trim()
) | Where-Object { $_ }
$baseFiles = @($baseRefs | ForEach-Object { Invoke-GitUtf8 -C $root ls-tree -r --name-only $_ -- backend/tests } | Sort-Object -Unique)
$testsDir = Join-Path $root 'backend\tests'
$newTests = @()
if ($baseFiles.Count -gt 0 -and (Test-Path -LiteralPath $testsDir)) {
    $newTests = @(Get-ChildItem -LiteralPath $testsDir -Recurse -File -Filter 'test_*.py' |
        Where-Object { $_.FullName -notmatch '\\__pycache__\\' } |
        ForEach-Object { $_.FullName.Substring($root.Length + 1).Replace('\', '/') } |
        Where-Object { $baseFiles -notcontains $_ } | Sort-Object)
} elseif (Test-Path -LiteralPath (Join-Path $root ($expectedTest -replace '/', '\'))) {
    # 配布の版が見つからないときは、指定の名前だけを見る
    $newTests = @($expectedTest)
}
if ($newTests.Count -eq 0) {
    Write-Host "  なし  $expectedTest（No.4 で作るテスト）" -ForegroundColor Yellow
    $missing += $expectedTest
} else {
    foreach ($t in $newTests) { Write-Host "  あり  $t（No.4 で足したテスト）" }
    if ($newTests -notcontains $expectedTest) {
        Write-Host "  テストのファイルの名前が、指定（$expectedTest）と違う。このまま提出してよい" -ForegroundColor Yellow
    }
}

# 3b. 書く場所を間違えていないかを確かめる（警告だけで、zip は作る）。
# No.4 の成果物は、新しいファイルか新しい節に書く。No.2・No.3 で書いたクーポンの分と事業部の要望は変えない。
# 「No.4 開始」のコミットと今を比べる。コミットが見つからないときは確かめない
$startCommit = "$(Invoke-GitUtf8 -C $root log -1 --format=%H -E '--grep=^No\.4 (開始|start)$')".Trim()
$misplaced = @()
if ($startCommit) {
    # 変わったファイルの一覧から選ぶ（PowerShell 5.1 は関数に渡した「--」を取り除くので、パスで絞らない）
    $changed = @(Invoke-GitUtf8 -C $root -c core.quotepath=false diff --name-only $startCommit HEAD)
    foreach ($f in @('docs/要件整理.md', 'docs/事業部の要望.md')) {
        if ($changed -contains $f) { $misplaced += "$f（No.4 では変えないファイル）" }
    }
    # 試験観点シートは、No.3 までのクーポンの節（「## 9. クーポン」から次の「## 」の前まで）だけを比べる。
    # No.4 で足すクーポンの次の版の節（10章など）は比べない
    function Get-CouponSection([string[]]$lines) {
        $out = New-Object System.Collections.Generic.List[string]
        $in = $false
        foreach ($l in $lines) {
            if ($l -match '^## ') { $in = ($l -match '^## 9\.\s*クーポン') }
            if ($in) { $out.Add($l.TrimEnd()) }
        }
        # 節の終わりの空行の数は比べない
        return ($out -join "`n").TrimEnd()
    }
    $sheet = 'docs/試験観点シート.md'
    # 無いファイルを show に渡すと git が標準エラーに書き、PowerShell 5.1 では止まるので、先にあるかを確かめる
    $inStart = @(Invoke-GitUtf8 -C $root -c core.quotepath=false ls-tree -r --name-only $startCommit) -contains $sheet
    $inHead = @(Invoke-GitUtf8 -C $root -c core.quotepath=false ls-tree -r --name-only HEAD) -contains $sheet
    $before = if ($inStart) { @(Invoke-GitUtf8 -C $root show "${startCommit}:$sheet") } else { @() }
    $after = if ($inHead) { @(Invoke-GitUtf8 -C $root show "HEAD:$sheet") } else { @() }
    if ($before.Count -gt 0 -and $after.Count -gt 0 -and (Get-CouponSection $before) -ne (Get-CouponSection $after)) {
        $misplaced += 'docs/試験観点シート.md の 9章（クーポンの次の版は新しい節に書く）'
    }
}
if ($misplaced.Count -gt 0) {
    Write-Host ''
    Write-Host '--- 書く場所の確認 ---'
    foreach ($m in $misplaced) { Write-Host "  変わっている  $m" -ForegroundColor Yellow }
    Write-Host '  No.4 の成果物を、No.3 までのクーポンの所（No.2 の要件整理・試験観点シートの 9章）に書いていないかを確かめる。書いていたら、正しい場所に移してコミットし、もう一度実行する。' -ForegroundColor Yellow
    Write-Host '  （わざと直したのなら、このまま提出してよい）' -ForegroundColor Yellow
}

# 4. zip の名前（提出先の各自のフォルダに置くので、名前は入れない）
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$desktop = [Environment]::GetFolderPath('Desktop')
$zipPath = Join-Path $desktop "${stamp}.zip"

function Test-Skip([IO.FileSystemInfo]$item) {
    if ($item.PSIsContainer) { return $skipDirs -contains $item.Name }
    foreach ($p in $skipFiles) { if ($item.Name -like $p) { return $true } }
    return $false
}

function Add-Tree($zip, [string]$dir, [string]$prefix) {
    $count = 0
    foreach ($item in Get-ChildItem -LiteralPath $dir -Force) {
        if (Test-Skip $item) { continue }
        $entry = if ($prefix) { "$prefix/$($item.Name)" } else { $item.Name }
        if ($item.PSIsContainer) {
            $count += Add-Tree $zip $item.FullName $entry
        } else {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $item.FullName, $entry)
            $count++
        }
    }
    return $count
}

# 5. zip を作る（同じ名前の zip があれば、上書きする）
if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
$zip =[IO.Compression.ZipFile]::Open($zipPath, [IO.Compression.ZipArchiveMode]::Create)
try {
    $n = Add-Tree $zip $root 'EShop'
    Write-Host ''
    Write-Host "EShop のファイル: $n 件（.venv・__pycache__・DB などは入れていない）"

    # Claude Code の会話の記録（EShop で使った分のうち、No.4 の開始より後の部分）
    $config = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
    $projects = Join-Path $config 'projects'
    $sessions = 0
    $encoded = $root -replace '[^A-Za-z0-9]', '-'

    # No.4 の開始時点は、04-01 で作る「No.4 開始」のコミットの時刻とする
    $startText = "$(Invoke-GitUtf8 -C $root log -1 --format=%cI -E '--grep=^No\.4 (開始|start)$')".Trim()
    $start = $null
    if ($startText) {
        $start = [DateTimeOffset]::Parse($startText, [Globalization.CultureInfo]::InvariantCulture)
        Write-Host "会話の記録は、No.4 の開始（$($start.ToLocalTime().ToString('yyyy-MM-dd HH:mm'))）より後の部分だけを入れる"
    } else {
        Write-Host '「No.4 開始」のコミットが見つからないので、会話の記録をすべて入れる' -ForegroundColor Yellow
    }

    function Get-LineTime($line) {
        # 1行が1つのJSON。時刻（timestamp）が無い行は $null を返す
        try { $j = $line | ConvertFrom-Json } catch { return $null }
        $p = $j.PSObject.Properties['timestamp']
        if (-not $p -or -not $p.Value) { return $null }
        $v = $p.Value
        if ($v -is [datetime]) {
            # PowerShell 7 は日時の型に変えて返す
            if ($v.Kind -eq [DateTimeKind]::Unspecified) { $v = [datetime]::SpecifyKind($v, [DateTimeKind]::Utc) }
            return [DateTimeOffset]$v.ToUniversalTime()
        }
        return [DateTimeOffset]::Parse([string]$v, [Globalization.CultureInfo]::InvariantCulture)
    }

    $utf8 = New-Object System.Text.UTF8Encoding($false)
    if (Test-Path $projects) {
        foreach ($d in Get-ChildItem -LiteralPath $projects -Directory -Force) {
            # 記録のフォルダ名は、作業フォルダのパスの英数字以外を「-」にしたもの（例：C--Users-yamada-ai-training-EShop）。
            # EShop と、その下のフォルダ（backend など）で使った分だけを集める
            if (-not ($d.Name -ieq $encoded -or $d.Name.StartsWith("$encoded-", [StringComparison]::OrdinalIgnoreCase))) { continue }
            foreach ($f in Get-ChildItem -LiteralPath $d.FullName -Recurse -File -Force) {
                $entry = "claude-sessions/$($d.Name)/" + $f.FullName.Substring($d.FullName.Length + 1).Replace('\', '/')
                if (-not $start -or $f.Extension -ne '.jsonl') {
                    if ($start -and $f.LastWriteTime -lt $start.LocalDateTime) { continue }
                    [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f.FullName, $entry)
                    $sessions++
                    continue
                }
                # 時刻のある行のうち、No.4 の開始より後のものだけを残す。
                # 時刻の無い行は入れない（過去の依頼文を含む行があり、開始より前の部分が混ざるため）
                $kept = New-Object System.Collections.Generic.List[string]
                foreach ($line in [IO.File]::ReadLines($f.FullName, $utf8)) {
                    if (-not $line) { continue }
                    $t = Get-LineTime $line
                    if ($null -ne $t -and $t -ge $start) { $kept.Add($line) }
                }
                if ($kept.Count -eq 0) { continue }
                $w = New-Object System.IO.StreamWriter($zip.CreateEntry($entry).Open(), $utf8)
                try { foreach ($line in $kept) { $w.Write($line); $w.Write("`n") } }
                finally { $w.Dispose() }
                $sessions++
            }
        }
    }
    Write-Host "Claude Code の会話の記録: $sessions 件"
    if ($sessions -eq 0) {
        Write-Host '会話の記録が0件。EShop のフォルダを開いた VS Code で Claude Code を使ったか確かめる。（使っていないなら、このままでよい）' -ForegroundColor Yellow
    }
}
finally {
    $zip.Dispose()
}

# 6. 結果
$size = [math]::Round((Get-Item -LiteralPath $zipPath).Length / 1MB, 1)
Write-Host ''
Write-Host "作成した: $zipPath（$size MB）" -ForegroundColor Green
if ($missing.Count -gt 0) {
    Write-Host "足りないファイルが $($missing.Count) 件ある。手順書を見直し、作ってからもう一度実行する。（このzipは消してよい）" -ForegroundColor Yellow
} else {
    Write-Host '提出に要るファイルはそろっている。'
}
Write-Host '次に、このzipを、提出先の自分のフォルダにアップロードする。'

