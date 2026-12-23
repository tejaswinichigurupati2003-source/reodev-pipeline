# Five stills (s1..s5.png) and five lines (lines.json) in -Src become a narrated MP4 at -Out, using the voice and encoder built into Windows.
param([string]$Src, [string]$Out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName System.Speech
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Editing.MediaComposition, Windows.Media.Editing, ContentType = WindowsRuntime]
$null = [Windows.Media.Editing.BackgroundAudioTrack, Windows.Media.Editing, ContentType = WindowsRuntime]
$null = [Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType = WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
function Wait-Op($op, $type) { $m = ($asTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; $t = $m.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
# PowerShell 5.1 cannot call Add on a WinRT list directly, hence the reflection.
function Add-To($list, $item, $type) { [System.Collections.Generic.ICollection``1].MakeGenericType($type).GetMethod('Add').Invoke($list, [object[]]@($item)) | Out-Null }

$lines = Get-Content "$Src\lines.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$tts = New-Object System.Speech.Synthesis.SpeechSynthesizer
$tts.SelectVoice('Microsoft Zira Desktop')
$comp = [Windows.Media.Editing.MediaComposition]::new()
$at = [TimeSpan]::Zero
for ($i = 1; $i -le $lines.Count; $i++) {
    $wav = "$Src\n$i.wav"
    $tts.SetOutputToWaveFile($wav); $tts.Speak($lines[$i - 1]); $tts.SetOutputToNull()
    $wf = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($wav)) ([Windows.Storage.StorageFile])
    $track = Wait-Op ([Windows.Media.Editing.BackgroundAudioTrack]::CreateFromFileAsync($wf)) ([Windows.Media.Editing.BackgroundAudioTrack])
    $dur = $track.OriginalDuration.Add([TimeSpan]::FromSeconds(1.2))
    $track.Delay = $at.Add([TimeSpan]::FromSeconds(0.4))
    $png = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync("$Src\s$i.png")) ([Windows.Storage.StorageFile])
    $clip = Wait-Op ([Windows.Media.Editing.MediaClip]::CreateFromImageFileAsync($png, $dur)) ([Windows.Media.Editing.MediaClip])
    Add-To $comp.Clips $clip ([Windows.Media.Editing.MediaClip])
    Add-To $comp.BackgroundAudioTracks $track ([Windows.Media.Editing.BackgroundAudioTrack])
    $at = $at.Add($dur)
}
$folder = Wait-Op ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync((Split-Path $Out))) ([Windows.Storage.StorageFolder])
$file = Wait-Op ($folder.CreateFileAsync((Split-Path $Out -Leaf), [Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile])
$profile = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateMp4([Windows.Media.MediaProperties.VideoEncodingQuality]::HD720p)
$profile.Video.Bitrate = 330000
$op = $comp.RenderToFileAsync($file, [Windows.Media.Editing.MediaTrimmingPreference]::Precise, $profile)
$m = ($asTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperationWithProgress`2' })[0]
$t = $m.MakeGenericMethod([Windows.Media.Transcoding.TranscodeFailureReason], [double]).Invoke($null, @($op))
$t.Wait(-1) | Out-Null
