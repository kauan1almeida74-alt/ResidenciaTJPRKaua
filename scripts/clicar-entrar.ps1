# Aperta ENTRAR no login do TJPR (host sso.tjpr.jus.br) na janela do Chrome que o painel acabou de abrir.
# Aprovado pelo usuario em 2026-12-19 (CLAUDE.md, "Sistemas externos"). Chamado por domains/entrar.py.
#
# Regras:
# - So a janela indicada (-Janela), e ela tem de ser do navegador esperado (chrome.exe ou msedge.exe).
# - So clica se a pagina for https no host exato sso.tjpr.jus.br (porta padrao, sem usuario na URL),
#   com um unico campo de senha ja preenchido pelo Chrome e um unico botao "ENTRAR", tudo no
#   documento principal (nada dentro de iframe). Na duvida, nao clica.
# - Nunca digita, nunca envia tecla, nunca le usuario, senha ou codigo. Do campo de senha so
#   confere se esta vazio (o Chrome entrega pontos no lugar dos caracteres) e descarta na hora.
# - Uma unica tentativa de clique no ENTRAR.
# - O Chrome so entrega a pagina a senha salva depois de um gesto. Se o campo aparecer vazio, faz um
#   unico clique de mouse numa area em branco da pagina de login, com a janela em primeiro plano, e
#   confere o campo de novo. Continua vazio: nao clica no ENTRAR.
# - Saida: uma palavra fixa, sem URL, titulo nem conteudo da pagina:
#   clicado, ja-logado, outra-pagina, campo-vazio, sem-botao, tempo, janela ou erro.
param(
  [Parameter(Mandatory = $true)][long]$Janela,
  [ValidateRange(1, 15)][int]$EsperaSegundos = 12,
  [string]$Navegador = "chrome"
)
$ErrorActionPreference = 'Stop'

$HostLogin = 'sso.tjpr.jus.br'
# A Intranet passa por aqui antes de redirecionar para o login: e so transicao.
$HostPortal = 'www.tjpr.jus.br'
$CaminhoPortal = '/c/portal/login'
$CaminhoCallback = '/c/portal/login/openidconnect'
$CaminhoLogado = '/group/'
$NomeBotao = 'ENTRAR'

try {
  Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
  $AE = [System.Windows.Automation.AutomationElement]
  $CT = [System.Windows.Automation.ControlType]
  $Auto = [System.Windows.Automation.Automation]
  $Descendentes = [System.Windows.Automation.TreeScope]::Descendants
  $Acima = [System.Windows.Automation.TreeWalker]::RawViewWalker
  $PadraoValor = [System.Windows.Automation.ValuePattern]::Pattern
  $PadraoClique = [System.Windows.Automation.InvokePattern]::Pattern

  $condDocumento = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, $CT::Document)
  $condBotao = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, $CT::Button)
  $condCampoOculto = New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, $CT::Edit)),
    (New-Object System.Windows.Automation.PropertyCondition($AE::IsPasswordProperty, $true))
  )

  if ($Navegador -ceq "edge") { $exeEsperado = "msedge.exe" }
  elseif ($Navegador -ceq "chrome") { $exeEsperado = "chrome.exe" }
  else { 'janela'; exit 0 }
  $raiz = $AE::FromHandle([IntPtr]$Janela)
  if ($raiz.Current.ClassName -cne 'Chrome_WidgetWin_1') { 'janela'; exit 0 }
  $processo = Get-Process -Id $raiz.Current.ProcessId
  if (-not $processo.Path -or [IO.Path]::GetFileName($processo.Path) -ne $exeEsperado) { 'janela'; exit 0 }
  Add-Type -AssemblyName WindowsBase
  Add-Type -Namespace Painel -Name Mouse -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, System.UIntPtr e);
'@
  [void][Painel.Mouse]::SetProcessDPIAware()
} catch {
  'erro'; exit 0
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

# login, ja-logado, carregando ou outra. A URL nao sai desta funcao.
function Get-Situacao($doc) {
  $vp = $null
  if (-not $doc.TryGetCurrentPattern($PadraoValor, [ref]$vp)) { return 'carregando' }
  $u = $null
  if (-not [Uri]::TryCreate([string]$vp.Current.Value, [UriKind]::Absolute, [ref]$u)) { return 'carregando' }
  if ($u.Scheme -cne 'https') { return 'carregando' }
  if ($u.Host -ceq $HostLogin -and $u.IsDefaultPort -and [string]::IsNullOrEmpty($u.UserInfo)) { return 'login' }
  if ($u.Host -ceq $HostPortal -and $u.IsDefaultPort -and [string]::IsNullOrEmpty($u.UserInfo)) {
    if ($u.AbsolutePath.StartsWith($CaminhoLogado, [StringComparison]::Ordinal)) { return 'ja-logado' }
    if ($u.AbsolutePath -ceq $CaminhoCallback -or $u.AbsolutePath.StartsWith("$CaminhoCallback/", [StringComparison]::Ordinal)) { return 'outra' }
    if ($u.AbsolutePath.StartsWith($CaminhoPortal, [StringComparison]::Ordinal)) { return 'carregando' }
  }
  return 'outra'
}

# Elementos que casam com $cond e cujo documento mais proximo e $doc (fora de iframe).
function Find-NoDocumento($doc, $cond) {
  $achados = New-Object System.Collections.ArrayList
  foreach ($el in $doc.FindAll($Descendentes, $cond)) {
    $dono = Get-DocumentoAcima $el
    if ($null -ne $dono -and $Auto::Compare($dono, $doc)) { [void]$achados.Add($el) }
  }
  return ,$achados
}

# So diz se o campo esta vazio; o valor (pontos) e descartado na hora.
function Test-Preenchido($campo) {
  $vp = $null
  if (-not $campo.TryGetCurrentPattern($PadraoValor, [ref]$vp)) { return $false }
  return ([string]$vp.Current.Value).Length -gt 0
}

# Um clique num ponto em branco do documento (margem esquerda). So clica se a janela estiver na
# frente e o que houver no ponto for o proprio documento ou um bloco sem acao.
function Invoke-Gesto($doc) {
  $alvo = [IntPtr]$Janela
  [void][Painel.Mouse]::SetForegroundWindow($alvo)
  Start-Sleep -Milliseconds 300
  if ([Painel.Mouse]::GetForegroundWindow() -ne $alvo) { return $false }
  $r = $doc.Current.BoundingRectangle
  if ($r.IsEmpty) { return $false }
  $x = [int]($r.X + 12)
  $y = [int]($r.Y + $r.Height / 2)
  $noPonto = $AE::FromPoint((New-Object System.Windows.Point($x, $y)))
  if (@($CT::Document, $CT::Group, $CT::Pane) -notcontains $noPonto.Current.ControlType) { return $false }
  if (-not $Auto::Compare($noPonto, $doc)) {
    $dono = Get-DocumentoAcima $noPonto
    if ($null -eq $dono -or -not $Auto::Compare($dono, $doc)) { return $false }
  }
  if (-not [Painel.Mouse]::SetCursorPos($x, $y)) { return $false }
  [Painel.Mouse]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
  [Painel.Mouse]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  return $true
}

$gestos = 0
$vazias = 0
$fim = [DateTime]::UtcNow.AddSeconds($EsperaSegundos)
$outra = 0
$ultimo = 'tempo'
while ([DateTime]::UtcNow -lt $fim) {
  try {
    $doc = Get-DocumentoPrincipal
    if ($null -ne $doc) {
      $situacao = Get-Situacao $doc
      if ($situacao -eq 'ja-logado') { 'ja-logado'; exit 0 }
      if ($situacao -eq 'outra') {
        $outra++
        # Outra pagina estavel por 2 s (por exemplo, ja logado): desiste sem clicar.
        if ($outra -ge 4) { 'outra-pagina'; exit 0 }
      } else {
        $outra = 0
      }
      if ($situacao -eq 'login') {
        $campos = Find-NoDocumento $doc $condCampoOculto
        $todosBotoes = Find-NoDocumento $doc $condBotao
        $botoes = @($todosBotoes | Where-Object { ([string]$_.Current.Name).Trim().ToUpperInvariant() -ceq $NomeBotao })
        $clique = $null
        if ($campos.Count -ne 1 -or $botoes.Count -ne 1) {
          $ultimo = 'sem-botao'
        } elseif (-not (Test-Preenchido $campos[0])) {
          $ultimo = 'campo-vazio'
          # Espera 1,5 s pelo preenchimento antes do unico clique em area em branco.
          $vazias++
          if ($vazias -ge 3 -and $gestos -eq 0 -and (Get-Situacao $doc) -eq 'login') {
            if (Invoke-Gesto $doc) { $gestos = 1 }
          }
        } elseif (-not $botoes[0].Current.IsEnabled -or $botoes[0].Current.IsOffscreen -or
                  -not $botoes[0].TryGetCurrentPattern($PadraoClique, [ref]$clique)) {
          $ultimo = 'sem-botao'
        } elseif ((Get-Situacao $doc) -ne 'login') {
          # A pagina mudou entre a conferencia e o clique: confere de novo na proxima volta.
          $ultimo = 'tempo'
        } else {
          # Unica tentativa: com ou sem erro, o script termina aqui.
          try { $clique.Invoke(); 'clicado' } catch { 'erro' }
          exit 0
        }
      }
    }
  } catch {
    # Pagina trocando no meio da consulta (elemento sumiu): tenta de novo ate o prazo.
    $ultimo = 'erro'
  }
  Start-Sleep -Milliseconds 500
}
$ultimo
