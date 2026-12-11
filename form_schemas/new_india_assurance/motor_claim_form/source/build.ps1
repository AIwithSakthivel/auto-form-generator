# One-shot build for this form. Output: ONE consolidated file, new_india_motor_claim_form.definition.json
#   1. template.html             -> document_templates/new_india_assurance_motor_claim_form_print.pdf
#   2. template.html#extract     -> definition.json  (template + data_schema + kvp_mapping + rendering + anchors)
#        data_schema and kvp_mapping are hand-maintained inside the definition file and carried over unchanged;
#        everything else is regenerated from the layout.
#   3. definition + samples/sample_claim.json -> samples/filled_preview.pdf (production filler, visual QA)
# Usage (from repo root):  powershell -ExecutionPolicy Bypass -File form_schemas\new_india_assurance\motor_claim_form\source\build.ps1
$ErrorActionPreference = 'Continue'   # Edge writes benign noise to stderr; failures are checked explicitly below
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$src   = $PSScriptRoot
$form  = Split-Path $src -Parent
$repo  = (Resolve-Path "$form\..\..\..").Path
$edge  = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw 'Need Microsoft Edge or Google Chrome for headless rendering.' }
$utf8  = New-Object Text.UTF8Encoding $false
$pdf   = Join-Path $repo 'document_templates\new_india_assurance_motor_claim_form_print.pdf'
$def   = Join-Path $form 'new_india_motor_claim_form.definition.json'

if (-not (Test-Path $def)) { throw "Missing $def (it holds the hand-maintained data_schema and kvp_mapping)." }
$existing = [IO.File]::ReadAllText($def)

# 1. template PDF
& $edge --headless=new --disable-gpu --no-pdf-header-footer "--print-to-pdf=$pdf" ([Uri](Join-Path $src 'template.html')).AbsoluteUri 2>$null | Out-Null
$sha = (Get-FileHash $pdf -Algorithm SHA256).Hash.ToLower()
Write-Host "template  : $pdf  sha256=$sha"

# work copy of the template with the data the extractor needs
$tmp = Join-Path $env:TEMP ('formbuild_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $tmp | Out-Null
Copy-Item (Join-Path $src 'emblem.png'), (Join-Path $src 'extract_anchors.js') $tmp
[IO.File]::WriteAllText("$tmp\existing_def.js", "var __def = ($existing);`nwindow.FORM_DATA_SCHEMA = __def.data_schema;`nwindow.FORM_KVP_MAPPING = __def.kvp_mapping || null;", $utf8)
$html = [IO.File]::ReadAllText((Join-Path $src 'template.html'))
$html = $html.Replace('<script src="extract_anchors.js"></script>', '<script src="existing_def.js"></script><script src="extract_anchors.js"></script>')
[IO.File]::WriteAllText("$tmp\template.html", $html, $utf8)
$url = ([Uri]"$tmp\template.html").AbsoluteUri

try {
  # 2. consolidated definition
  $dom = & $edge --headless=new --disable-gpu --virtual-time-budget=3000 --dump-dom "$url#extract" 2>$null | Out-String
  $m = [regex]::Match($dom, '<pre id="anchor-json">(.*?)</pre>', 'Singleline')
  if (-not $m.Success) { throw 'Extractor produced no output.' }
  $json = [Net.WebUtility]::HtmlDecode($m.Groups[1].Value).Replace('__SHA256__', $sha)
  $obj = $json | ConvertFrom-Json
  if ($obj.build_errors.Count -gt 0) { throw ('Build errors: ' + ($obj.build_errors -join '; ')) }
  if (-not $obj.data_schema) { throw 'data_schema missing from output.' }
  [IO.File]::WriteAllText($def, $json, $utf8)
  Write-Host "definition: $def  ($($obj.anchors.Count) anchors on $($obj.rendering.pages.Count) pages)"
}
finally { Remove-Item $tmp -Recurse -Force }

# 3. filled preview with the production filler
& (Join-Path $repo '.venv\Scripts\python.exe') (Join-Path $src 'preview_fill.py')
