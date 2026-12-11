[CmdletBinding()]
param (
    [Parameter(Mandatory = $false)]
    [string]$ConfigPath = ".\nb3_multipass_workflow.json",

    [Parameter(Mandatory = $false)]
    [ValidateSet("multi-pass", "combined-pass-1", "single-pass")]
    [string]$Mode = "multi-pass",

    [Parameter(Mandatory = $false)]
    [string]$OutputDir,

    [Parameter(Mandatory = $false)]
    [switch]$CopyToClipboard
)

function Build-Nb3Pass1aPrompt {
    param ([pscustomobject]$Config, [string]$BaseRefLabel = "original image")
    $pass1a = $Config.passes.pass_1a
    $items = if ($pass1a.remove_items -and @($pass1a.remove_items).Count -gt 0) { (@($pass1a.remove_items) -join " and ") } else { "unwanted items and clutter" }
    $surface = if ($pass1a.restore_surface) { $pass1a.restore_surface } else { "underlying surface" }
    $lightingText = if ($pass1a.lighting -eq "even_neutral") { "Keep the lighting even and neutral across the scene." } else { "Keep lighting consistent across the restored surface." }
    $exclusionText = if ($pass1a.exclude_new_objects) { "Do not add any new objects during this pass." } else { "" }
    return (@("Using the $BaseRefLabel as the base, keep the camera angle, framing, and main scene geometry unchanged.", "Remove $items cleanly and restore the $surface seamlessly with matching texture.", $lightingText, $exclusionText) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }) -join " "
}

function Build-Nb3Pass1bPrompt {
    param ([pscustomobject]$Config, [string]$BaseRefLabel = "Pass 1a image")
    $pass1b = $Config.passes.pass_1b
    $additions = @($pass1b.additions)
    $placementClause = if ($additions.Count -gt 0) { (($additions | ForEach-Object { "place a $($_.item) at the $($_.anchor)" }) -join ", and ") + "." } else { "keep the cleared area open with no additional items." }
    $spacingText = if ($pass1b.spacing_rule -eq "distinct_anchors_with_clear_gap") { "Keep each item at its distinct anchor with clear open space between them and no overlap or crowding." } else { "Maintain clear spacing between placed items." }
    $lightingText = if ($pass1b.lighting -eq "even_neutral") { "Keep the lighting even and neutral across the scene so object boundaries and surface contact are clear." } else { "Keep lighting consistent across the scene." }
    return @("Using the $BaseRefLabel as the base, keep the camera angle, restored surface, and existing layout unchanged.", "In the cleared area, $placementClause", $spacingText, $lightingText) -join " "
}

function Build-Nb3CombinedPass1Prompt {
    param ([pscustomobject]$Config, [string]$BaseRefLabel = "original image")
    $pass1a = $Config.passes.pass_1a
    $pass1b = $Config.passes.pass_1b
    $additions = @($pass1b.additions)
    $items = if ($pass1a.remove_items -and @($pass1a.remove_items).Count -gt 0) { (@($pass1a.remove_items) -join " and ") } else { "unwanted items and clutter" }
    $surface = if ($pass1a.restore_surface) { $pass1a.restore_surface } else { "underlying surface" }
    $placementClause = if ($additions.Count -gt 0) { (($additions | ForEach-Object { "place a $($_.item) at the $($_.anchor)" }) -join ", and ") + "." } else { "keep the cleared area open with no additional items." }
    $spacingText = if ($pass1b.spacing_rule -eq "distinct_anchors_with_clear_gap") { "Keep each added item at its distinct anchor with clear open space between them and no overlap or crowding." } else { "Maintain clear spacing between placed items." }
    $lightingText = if ($pass1a.lighting -eq "even_neutral" -or $pass1b.lighting -eq "even_neutral") { "Keep the lighting even and neutral across the scene so object boundaries and surface contact remain clear." } else { "Keep lighting consistent across the scene." }
    return @("Using the $BaseRefLabel as the base, keep the camera angle, framing, and main scene geometry unchanged.", "First remove $items cleanly and restore the $surface seamlessly; then in the cleared area, $placementClause", $spacingText, $lightingText) -join " "
}

function Build-Nb3Pass2Prompt {
    param ([pscustomobject]$Config, [string]$BaseRefLabel = "Pass 1b image")
    $pass2 = $Config.passes.pass_2
    $warmSource = $pass2.warm_source
    $coolSource = $pass2.cool_source
    $ambientText = if ($coolSource.level -eq "low_subdued") { "low, subdued cool ambient light in the wider room and deeper shadows" } else { "soft cool ambient fill light across the wider room and shadows" }
    $textureText = if ($pass2.preserve_texture) { "while preserving natural material textures and fine surface grain" } else { "" }
    $warmTone = ($warmSource.tone -replace "_", " ")
    $shadowFalloff = ($pass2.shadow_falloff -replace "_", " ")
    return @("Using the $BaseRefLabel as the base, keep the camera angle, scene geometry, and exact positions of all existing and newly placed items unchanged.", "Cast a $warmTone $($warmSource.type) glow from the $($warmSource.position) across nearby surfaces and edges, paired with $ambientText.", ("Keep shadow falloff $shadowFalloff and preserve $($pass2.edge_highlights) edge highlights along key contours $textureText").Trim()) -join " "
}

function Build-Nb3SinglePassPrompt {
    param ([pscustomobject]$Config, [string]$BaseRefLabel = "original image")
    $pass1a = $Config.passes.pass_1a
    $pass1b = $Config.passes.pass_1b
    $pass2 = $Config.passes.pass_2
    $additions = @($pass1b.additions)
    $items = if ($pass1a.remove_items -and @($pass1a.remove_items).Count -gt 0) { (@($pass1a.remove_items) -join " and ") } else { "unwanted items and clutter" }
    $surface = if ($pass1a.restore_surface) { $pass1a.restore_surface } else { "underlying surface" }
    $placementClause = if ($additions.Count -gt 0) { (($additions | ForEach-Object { "place a $($_.item) at the $($_.anchor)" }) -join ", and ") + "." } else { "keep the cleared area open with no additional items." }
    $spacingText = if ($pass1b.spacing_rule -eq "distinct_anchors_with_clear_gap") { "Keep each added item at its distinct anchor with clear open space between them and no overlap or crowding." } else { "Maintain clear spacing between placed items." }
    $warmSource = $pass2.warm_source
    $coolSource = $pass2.cool_source
    $ambientText = if ($coolSource.level -eq "low_subdued") { "low, subdued cool ambient light in the wider room and deeper shadows" } else { "soft cool ambient fill light across the wider room and shadows" }
    $textureText = if ($pass2.preserve_texture) { "while preserving natural material textures and fine surface grain" } else { "" }
    $warmTone = ($warmSource.tone -replace "_", " ")
    $shadowFalloff = ($pass2.shadow_falloff -replace "_", " ")
    return @("Using the $BaseRefLabel as the base, keep the camera angle, framing, and main scene geometry unchanged.", "Remove $items cleanly, restore the $surface seamlessly, and in the cleared area, $placementClause", $spacingText, "Cast a $warmTone $($warmSource.type) glow from the $($warmSource.position) across nearby surfaces and edges, paired with $ambientText.", ("Keep shadow falloff $shadowFalloff and preserve $($pass2.edge_highlights) edge highlights along key contours $textureText").Trim()) -join " "
}

function Write-Nb3Clipboard {
    param ([string]$Text)
    if (Get-Command -Name Set-Clipboard -ErrorAction SilentlyContinue) {
        try { Set-Clipboard -Value $Text; return $true } catch {}
    }
    if (Get-Command -Name pbcopy -ErrorAction SilentlyContinue) {
        $Text | pbcopy; return $true
    }
    return $false
}

if (-not (Test-Path -Path $ConfigPath)) { throw "Config file not found: $ConfigPath" }
$config = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json

$prompts = switch ($Mode) {
    "multi-pass" {
        [ordered]@{
            Pass_1a = Build-Nb3Pass1aPrompt -Config $config -BaseRefLabel "original image"
            Pass_1b = Build-Nb3Pass1bPrompt -Config $config -BaseRefLabel "Pass 1a image"
            Pass_2  = Build-Nb3Pass2Prompt -Config $config -BaseRefLabel "Pass 1b image"
        }
    }
    "combined-pass-1" {
        [ordered]@{
            Pass_1_Combined = Build-Nb3CombinedPass1Prompt -Config $config -BaseRefLabel "original image"
            Pass_2          = Build-Nb3Pass2Prompt -Config $config -BaseRefLabel "Pass 1 image"
        }
    }
    "single-pass" {
        [ordered]@{
            Single_Pass = Build-Nb3SinglePassPrompt -Config $config -BaseRefLabel "original image"
        }
    }
}

$formattedBlocks = foreach ($entry in $prompts.GetEnumerator()) {
    "=== $($entry.Key) ==="
    $entry.Value
    ""
}
$combinedOutput = ($formattedBlocks -join [Environment]::NewLine).TrimEnd()
Write-Output $combinedOutput

if (-not [string]::IsNullOrWhiteSpace($OutputDir)) {
    if (-not (Test-Path -Path $OutputDir)) { New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null }
    foreach ($entry in $prompts.GetEnumerator()) {
        Set-Content -Path (Join-Path -Path $OutputDir -ChildPath "$($Mode)_$($entry.Key).txt") -Value $entry.Value -Encoding UTF8
    }
    Set-Content -Path (Join-Path -Path $OutputDir -ChildPath "$($Mode)_all_prompts.txt") -Value $combinedOutput -Encoding UTF8
    Write-Output "`n[Saved] $OutputDir"
}

if ($CopyToClipboard -and (Write-Nb3Clipboard -Text $combinedOutput)) {
    Write-Output "[Copied] Clipboard updated."
}
