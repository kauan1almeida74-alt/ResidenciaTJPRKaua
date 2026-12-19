# Mostra um aviso do Windows. Uso: powershell -File scripts\avisar.ps1 -Titulo "..." -Mensagem "..."
# Nunca passe CPF, senha, número de processo ou nome de pessoa no aviso.
param(
  [Parameter(Mandatory = $true)][string]$Titulo,
  [Parameter(Mandatory = $true)][string]$Mensagem
)
$ErrorActionPreference = 'Stop'
function ConvertTo-XmlTexto([string]$t) { [Security.SecurityElement]::Escape($t) }
try {
  [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
  [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
  $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
  $xml.LoadXml("<toast scenario='reminder'><visual><binding template='ToastGeneric'><text>$(ConvertTo-XmlTexto $Titulo)</text><text>$(ConvertTo-XmlTexto $Mensagem)</text></binding></visual><actions><action content='OK' arguments='ok' activationType='foreground'/></actions></toast>")
  $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
  [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
  'aviso: notificacao'
} catch {
  Add-Type -AssemblyName System.Windows.Forms
  $icone = New-Object System.Windows.Forms.NotifyIcon
  $icone.Icon = [System.Drawing.SystemIcons]::Warning
  $icone.Visible = $true
  $icone.ShowBalloonTip(15000, $Titulo, $Mensagem, [System.Windows.Forms.ToolTipIcon]::Warning)
  Start-Sleep -Seconds 15
  $icone.Dispose()
  'aviso: balao'
}
