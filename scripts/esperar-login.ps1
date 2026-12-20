# Espera o login do TJPR terminar na janela do Chrome que o painel abriu. So LEITURA.
# Chamado por domains/login.py (aprovado pelo usuario em 2026-12-19).
#
# Regras:
# - So a janela indicada (-Janela), e ela tem de ser do navegador esperado (chrome.exe ou msedge.exe).
# - Nenhum clique, nenhuma tecla, nenhuma leitura de campo: so o endereco do documento principal
#   da janela, conferido aqui dentro e descartado na hora.
# - "Logado" = documento principal em https, host exato www.tjpr.jus.br, porta padrao, sem usuario
#   na URL, caminho comecando com /group/ (o login real volta para /group/guest), estavel por 3 s.
# - Confere a cada 1 s.
# - Saida: uma palavra fixa, sem URL, titulo nem conteudo da pagina:
#   logado, erro-portal, tempo, janela (janela invalida ou fechada) ou erro.
param(
  [Parameter(Mandatory = $true)][long]$Janela,
  [ValidateRange(1, 1800)][int]$EsperaSegundos = 300,
  [string]$Navegador = "chrome"
)
$ErrorActionPreference = 'Stop'

$HostLogado = 'www.tjpr.jus.br'
$CaminhoLogado = '/group/'
$CaminhoCallback = '/c/portal/login/openidconnect'
$EstavelSegundos = 3
$CallbackTravadoSegundos = 8

try {
  Add-Type -Namespace Painel -Name JanelaLogin -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool IsWindow(System.IntPtr h);
'@
  if ($Janela -le 0 -or -not [Painel.JanelaLogin]::IsWindow([IntPtr]$Janela)) { 'janela'; exit 0 }
  Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
  $AE = [System.Windows.Automation.AutomationElement]
  $CT = [System.Windows.Automation.ControlType]
  $Auto = [System.Windows.Automation.Automation]
  $Descendentes = [System.Windows.Automation.TreeScope]::Descendants
  $Acima = [System.Windows.Automation.TreeWalker]::RawViewWalker
  $PadraoValor = [System.Windows.Automation.ValuePattern]::Pattern
  $condDocumento = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, $CT::Document)
} catch {
  'erro'; exit 0
}

try {
  if ($Navegador -ceq "edge") { $exeEsperado = "msedge.exe" }
  elseif ($Navegador -ceq "chrome") { $exeEsperado = "chrome.exe" }
  else { 'janela'; exit 0 }
  $raiz = $AE::FromHandle([IntPtr]$Janela)
  if ($raiz.Current.ClassName -cne 'Chrome_WidgetWin_1') { 'janela'; exit 0 }
  $pid0 = $raiz.Current.ProcessId
  $processo = Get-Process -Id $pid0
  if (-not $processo.Path -or [IO.Path]::GetFileName($processo.Path) -ne $exeEsperado) { 'janela'; exit 0 }
} catch {
  'janela'; exit 0
}

# Documento mais proximo acima de $el (sem contar $el); $null se chegar a janela.
function Get-DocumentoAcima($el) {
  $p = $Acima.GetParent($el)
  while ($null -ne $p -and -not $Auto::Compare($p, $raiz)) {
    if ($p.Current.ControlType -eq $CT::Document) { return $p }
    $p = $Acima.GetParent($p)
  }
  return $null
}

# O unico documento de pagina sem outro documento acima (o da aba da janela); $null se nao houver um so.
function Get-DocumentoPrincipal {
  $topo = New-Object System.Collections.ArrayList
  foreach ($d in $raiz.FindAll($Descendentes, $condDocumento)) {
    if ($null -eq (Get-DocumentoAcima $d)) { [void]$topo.Add($d) }
  }
  if ($topo.Count -eq 1) { return $topo[0] }
  return $null
}

# $true so se o documento estiver na Intranet logada. A URL nao sai desta funcao.
function Test-Logado($doc) {
  $vp = $null
  if (-not $doc.TryGetCurrentPattern($PadraoValor, [ref]$vp)) { return $false }
  $u = $null
  if (-not [Uri]::TryCreate([string]$vp.Current.Value, [UriKind]::Absolute, [ref]$u)) { return $false }
  if ($u.Scheme -cne 'https') { return $false }
  if ($u.Host -cne $HostLogado -or -not $u.IsDefaultPort) { return $false }
  if (-not [string]::IsNullOrEmpty($u.UserInfo)) { return $false }
  return $u.AbsolutePath.StartsWith($CaminhoLogado, [StringComparison]::Ordinal)
}

# $true so se o documento parou no callback OIDC da Intranet. A URL nao sai desta funcao.
function Test-CallbackTravado($doc) {
  $vp = $null
  if (-not $doc.TryGetCurrentPattern($PadraoValor, [ref]$vp)) { return $false }
  $u = $null
  if (-not [Uri]::TryCreate([string]$vp.Current.Value, [UriKind]::Absolute, [ref]$u)) { return $false }
  if ($u.Scheme -cne 'https') { return $false }
  if ($u.Host -cne $HostLogado -or -not $u.IsDefaultPort) { return $false }
  if (-not [string]::IsNullOrEmpty($u.UserInfo)) { return $false }
  $caminho = $u.AbsolutePath
  return ($caminho -ceq $CaminhoCallback -or $caminho.StartsWith("$CaminhoCallback/", [StringComparison]::Ordinal))
}

# A janela ainda existe e ainda e do mesmo processo do Chrome?
function Test-Janela {
  if (-not [Painel.JanelaLogin]::IsWindow([IntPtr]$Janela)) { return $false }
  try { return ($raiz.Current.ProcessId -eq $pid0) } catch { return $false }
}

$fim = [DateTime]::UtcNow.AddSeconds($EsperaSegundos)
$logadoDesde = $null
$callbackDesde = $null
$erros = 0
while ([DateTime]::UtcNow -lt $fim) {
  if (-not (Test-Janela)) { 'janela'; exit 0 }
  try {
    $doc = Get-DocumentoPrincipal
    if ($null -ne $doc -and (Test-Logado $doc)) {
      $callbackDesde = $null
      if ($null -eq $logadoDesde) { $logadoDesde = [DateTime]::UtcNow }
      if (([DateTime]::UtcNow - $logadoDesde).TotalSeconds -ge $EstavelSegundos) { 'logado'; exit 0 }
    } elseif ($null -ne $doc -and (Test-CallbackTravado $doc)) {
      $logadoDesde = $null
      if ($null -eq $callbackDesde) { $callbackDesde = [DateTime]::UtcNow }
      if (([DateTime]::UtcNow - $callbackDesde).TotalSeconds -ge $CallbackTravadoSegundos) { 'erro-portal'; exit 0 }
    } else {
      $logadoDesde = $null
      $callbackDesde = $null
    }
    $erros = 0
  } catch {
    # Pagina trocando no meio da consulta: tenta de novo. Erro seguido por 15 s: desiste.
    $logadoDesde = $null
    $callbackDesde = $null
    $erros++
    if ($erros -ge 15) {
      if (Test-Janela) { 'erro' } else { 'janela' }
      exit 0
    }
  }
  Start-Sleep -Seconds 1
}
'tempo'
