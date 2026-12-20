# Instalador do painel do gabinete num computador novo (chamado pelo instalar.bat).
#   instalar.bat            instala o que falta; pergunta antes de instalar programa ou mexer fora do projeto
#   instalar.bat --simular  só mostra o que faria, sem mudar nada
# Pode ser rodado de novo: o que já está pronto é pulado.
# Nunca pede senha, CPF ou chave de acesso, e nunca mostra o conteúdo de config\acessos.local.json.
# Guia passo a passo: docs\instalacao-novo-computador.md

# Os erros são conferidos pelo código de saída de cada comando.
$ErrorActionPreference = 'Continue'

$Simular = $false
foreach ($argumento in $args) {
    if ($argumento -in '--simular', '-simular', '/simular') {
        $Simular = $true
    } else {
        # Um erro de digitação não pode virar uma instalação de verdade.
        Write-Host "Opção desconhecida: $argumento. Use 'instalar.bat' ou 'instalar.bat --simular'."
        exit 2
    }
}

$Raiz = Split-Path -Parent $PSScriptRoot
$PastaNode = Join-Path $env:ProgramFiles 'nodejs'
$Npm = Join-Path $PastaNode 'npm.cmd'
$Npx = Join-Path $PastaNode 'npx.cmd'
$Pendencias = New-Object System.Collections.Generic.List[string]

function Show-Titulo($texto) { Write-Host ''; Write-Host "== $texto ==" -ForegroundColor Cyan }
function Show-Ok($texto) { Write-Host "  [ok] $texto" -ForegroundColor Green }
function Show-Simulacao($texto) { Write-Host "  [simulação] faria: $texto" -ForegroundColor Yellow }
function Add-Pendencia($texto) {
    Write-Host "  [pendente] $texto" -ForegroundColor Yellow
    $Pendencias.Add($texto)
}
function Stop-Instalacao($texto) {
    Write-Host ''
    Write-Host "PAROU: $texto" -ForegroundColor Red
    Write-Host 'Corrija o problema acima e rode instalar.bat de novo (o que já ficou pronto é pulado).'
    exit 1
}
function Read-SimNao($pergunta) {
    return (Read-Host "  $pergunta (S/N)") -match '^\s*[sS]'
}
function Invoke-Passo($descricao, [scriptblock]$comando) {
    if ($Simular) { Show-Simulacao $descricao; return }
    Write-Host "  $descricao..."
    $global:LASTEXITCODE = 0
    try { & $comando } catch { Stop-Instalacao "falhou: $descricao. $($_.Exception.Message)" }
    if ($LASTEXITCODE -ne 0) { Stop-Instalacao "falhou: $descricao. Veja a mensagem acima (internet, antivírus ou espaço em disco)." }
    Show-Ok $descricao
}

# Programa recém-instalado só aparece nesta janela depois de reler o PATH do Windows.
function Update-CaminhoDeBusca {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
}

function Find-Git {
    $comando = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($comando) { return $comando.Source }
}

function Find-Python313 {
    $candidatos = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
        (Join-Path $env:ProgramFiles 'Python313\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-3.13-64\python.exe')
    )
    # Sem o comando "py": ele pode instalar Python sozinho ou parar esperando uma resposta escondida.
    foreach ($caminho in $candidatos) { if (Test-Path -LiteralPath $caminho) { return $caminho } }
}

# O painel, o .mcp.json e o iniciar-painel.cmd usam o Node em C:\Program Files\nodejs.
function Find-Node {
    $node = Join-Path $PastaNode 'node.exe'
    if (-not (Test-Path -LiteralPath $node)) { return }
    $versao = & $node --version 2>$null
    if ($versao -match '^v(\d+)\.' -and [int]$Matches[1] -ge 22) { return $node }
}

function Find-Chrome {
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
        if (-not $base) { continue }
        $caminho = Join-Path $base 'Google\Chrome\Application\chrome.exe'
        if (Test-Path -LiteralPath $caminho) { return $caminho }
    }
}

function Find-ClaudeCode {
    $nativo = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
    if (Test-Path -LiteralPath $nativo) { return $nativo }
    # O "Claude.exe" da pasta WindowsApps é o app desktop, não o comando de terminal.
    $comando = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\Claude.exe' } | Select-Object -First 1
    if ($comando) { return $comando.Source }
}

# Se o programa faltar, pergunta e instala pelo winget. Não devolve nada: assim a saída do winget
# vai direto para a tela, inclusive a pergunta sobre os termos.
function Install-Programa($nome, $idWinget, $linkManual, [scriptblock]$procurar, [switch]$Obrigatorio) {
    if (& $procurar) { Show-Ok "$nome já instalado."; return }
    if ($Simular) { Show-Simulacao "perguntar e instalar $nome (winget install -e --id $idWinget)"; return }

    $semEle = "Instale à mão ($linkManual) e rode de novo."
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        if ($Obrigatorio) { Stop-Instalacao "falta $nome e este Windows não tem o winget. $semEle" }
        Add-Pendencia "$nome não instalado. $semEle"
        return
    }
    Write-Host "  Falta: $nome. O Windows pode pedir permissão, e o winget pode pedir para aceitar os termos (digite Y)."
    if (-not (Read-SimNao "Instalar $nome agora?")) {
        if ($Obrigatorio) { Stop-Instalacao "$nome é necessário. $semEle" }
        Add-Pendencia "$nome não instalado ($linkManual)."
        return
    }
    & winget install -e --id $idWinget --source winget
    $codigo = $LASTEXITCODE
    Update-CaminhoDeBusca
    if (& $procurar) { Show-Ok "$nome instalado."; return }
    $aviso = "$nome não foi encontrado depois da instalação (código do winget: $codigo). Feche esta janela e rode instalar.bat de novo; se continuar, instale à mão: $linkManual"
    if ($Obrigatorio) { Stop-Instalacao $aviso }
    Add-Pendencia $aviso
}

Write-Host 'Painel do gabinete - instalação'
Write-Host "Pasta do projeto: $Raiz"
if ($Simular) { Write-Host 'MODO SIMULAÇÃO: nada será instalado nem alterado.' -ForegroundColor Yellow }
if ($Raiz -like '*OneDrive*') {
    Write-Host 'Aviso: a pasta está no OneDrive, que vai sincronizar milhares de arquivos. Prefira, por exemplo, C:\Projetos.' -ForegroundColor Yellow
}
foreach ($necessario in 'requirements-dev.txt', 'frontend\package-lock.json', 'config\acessos.exemplo.json') {
    if (-not (Test-Path -LiteralPath (Join-Path $Raiz $necessario))) {
        Stop-Instalacao "não achei $necessario. Rode o instalar.bat de dentro da pasta do projeto, baixada com git clone."
    }
}

Show-Titulo '1/8 Programas'
Install-Programa 'Git' 'Git.Git' 'https://git-scm.com/install/windows' { Find-Git } -Obrigatorio
Install-Programa 'Python 3.13' 'Python.Python.3.13' 'https://www.python.org/downloads/windows/' { Find-Python313 } -Obrigatorio
if ((Test-Path -LiteralPath (Join-Path $PastaNode 'node.exe')) -and -not (Find-Node)) {
    $antigo = 'o Node.js instalado é antigo. Rode no PowerShell: winget upgrade -e --id OpenJS.NodeJS.LTS'
    if ($Simular) { Add-Pendencia $antigo } else { Stop-Instalacao $antigo }
}
Install-Programa 'Node.js (versão LTS)' 'OpenJS.NodeJS.LTS' 'https://nodejs.org/pt' { Find-Node } -Obrigatorio
Install-Programa 'Google Chrome' 'Google.Chrome' 'https://www.google.com/chrome/' { Find-Chrome }
Install-Programa 'Claude Code (comando claude)' 'Anthropic.ClaudeCode' 'https://code.claude.com/docs/en/setup' { Find-ClaudeCode }
$Git = Find-Git
$Python = Find-Python313
$Claude = Find-ClaudeCode

Show-Titulo '2/8 Bloqueio de dado pessoal no Git (hooks)'
if (-not (Test-Path -LiteralPath (Join-Path $Raiz '.git'))) {
    Add-Pendencia 'A pasta não é um clone do Git (foi baixada em ZIP?). Baixe com git clone, como no guia.'
} else {
    Invoke-Passo 'ligar o bloqueio antes do commit (core.hooksPath .githooks)' { & $Git -C $Raiz config core.hooksPath .githooks }
}

Show-Titulo '3/8 Ambiente Python (.venv)'
$PythonVenv = Join-Path $Raiz '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $PythonVenv) {
    & $PythonVenv -c 'import sys' 2>$null
    if ($LASTEXITCODE -ne 0) { Stop-Instalacao 'a pasta .venv não funciona neste computador (veio de outro?). Apague a pasta .venv e rode de novo.' }
    Show-Ok '.venv já existe.'
} else {
    Invoke-Passo 'criar a pasta .venv' { & $Python -m venv (Join-Path $Raiz '.venv') }
}
Invoke-Passo 'instalar os pacotes Python (requirements-dev.txt)' {
    & $PythonVenv -m pip install --disable-pip-version-check -r (Join-Path $Raiz 'requirements-dev.txt')
}

Show-Titulo '4/8 Tela do painel (front-end)'
$Front = Join-Path $Raiz 'frontend'
$Trava = Join-Path $Front 'package-lock.json'
$Marca = Join-Path $Front 'node_modules\.package-lock.json'
if ((Test-Path -LiteralPath $Marca) -and (Get-Item -LiteralPath $Marca).LastWriteTime -ge (Get-Item -LiteralPath $Trava).LastWriteTime) {
    Show-Ok 'pacotes do front-end já instalados.'
} else {
    Invoke-Passo 'instalar os pacotes do front-end (npm ci)' { & $Npm --prefix $Front ci --no-audit --no-fund }
}
Invoke-Passo 'compilar a tela do painel (npm run build)' { & $Npm --prefix $Front run build }

Show-Titulo '5/8 Arquivo de acessos'
$Local = Join-Path $Raiz 'config\acessos.local.json'
if (Test-Path -LiteralPath $Local) {
    Show-Ok 'config\acessos.local.json já existe; não foi tocado.'
} elseif ($Simular) {
    Show-Simulacao 'perguntar pelo acessos.local.json do computador antigo e copiar (ou criar a partir do exemplo)'
} else {
    Write-Host '  Trouxe o acessos.local.json do computador antigo (num pendrive, por exemplo)?'
    Write-Host '  Arraste o arquivo para esta janela e aperte Enter. Para preencher do zero, só aperte Enter.'
    $origem = "$(Read-Host '  Arquivo')".Trim().Trim('"')
    if (-not $origem) {
        Invoke-Passo 'criar config\acessos.local.json a partir do exemplo' {
            Copy-Item -LiteralPath (Join-Path $Raiz 'config\acessos.exemplo.json') -Destination $Local -ErrorAction Stop
        }
        Add-Pendencia 'Preencha config\acessos.local.json com seus links (passo 4 do guia).'
    } else {
        if (-not (Test-Path -LiteralPath $origem -PathType Leaf)) { Stop-Instalacao 'não achei o arquivo informado.' }
        # A mensagem do erro não é mostrada: poderia trazer um trecho do arquivo.
        try { $acessos = Get-Content -LiteralPath $origem -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop }
        catch { Stop-Instalacao 'o arquivo informado não é um JSON válido.' }
        if (-not $acessos.etapas) { Stop-Instalacao 'esse não parece ser o acessos.local.json (não tem "etapas").' }
        $acessos = $null
        Invoke-Passo 'copiar os seus acessos para config\acessos.local.json' {
            Copy-Item -LiteralPath $origem -Destination $Local -ErrorAction Stop
        }
        Add-Pendencia 'Acessos copiados. Confira perfil_chrome e monitores, que podem mudar neste computador (passo 5 do guia).'
    }
}

Show-Titulo '6/8 Playwright MCP (deixa baixado)'
$Mcp = Join-Path $Raiz '.mcp.json'
$Pacote = $null
if (Test-Path -LiteralPath $Mcp) {
    $Pacote = [regex]::Match((Get-Content -LiteralPath $Mcp -Raw), '@playwright/mcp@[0-9A-Za-z.\-]+').Value
}
if (-not $Pacote) {
    Add-Pendencia 'Não achei a versão do @playwright/mcp no .mcp.json.'
} elseif ($Simular) {
    Show-Simulacao "baixar $Pacote para o cache do npx"
} else {
    Write-Host "  baixando $Pacote..."
    & $Npx -y $Pacote --version
    if ($LASTEXITCODE -eq 0) { Show-Ok "$Pacote pronto." } else { Add-Pendencia "Não baixou $Pacote (internet?). Sem ele a automação do navegador não roda: rode o instalar.bat de novo." }
}

Show-Titulo '7/8 Plugin e skills do Claude Code'
$Registrador = Join-Path $PSScriptRoot 'registrar_plugin.py'
$Mercado = Join-Path $Raiz '.claude-plugin\marketplace.json'
if (-not (Test-Path -LiteralPath $Mercado)) {
    Add-Pendencia 'Não achei .claude-plugin\marketplace.json; nenhum plugin instalado.'
} else {
    $dadosMercado = Get-Content -LiteralPath $Mercado -Raw -Encoding UTF8 | ConvertFrom-Json
    $nomeMercado = $dadosMercado.name
    # 0 registrado aqui, 10 falta, 11 aponta para outra pasta, 1 erro (ver registrar_plugin.py).
    $situacao = 10
    if ($Python) {
        & $Python $Registrador estado
        $situacao = $LASTEXITCODE
    }
    if ($situacao -eq 1) {
        Add-Pendencia 'O plugin não foi registrado: veja a mensagem acima.'
    } elseif ($situacao -eq 0) {
        Show-Ok 'plugin já registrado nesta pasta.'
    } elseif ($Simular) {
        Show-Simulacao "perguntar e registrar o marketplace '$nomeMercado' desta pasta e instalar os plugins dele"
    } else {
        if ($situacao -eq 11) {
            Write-Host "  O Claude Code já tem um '$nomeMercado' apontando para outra pasta."
            $pergunta = 'Trocar para a pasta deste projeto?'
        } else {
            $pergunta = "Registrar o plugin '$nomeMercado' no Claude Code (muda a configuração do seu usuário)?"
        }
        if (-not (Read-SimNao $pergunta)) {
            Add-Pendencia 'Plugin não registrado nesta pasta.'
        } elseif ($Claude) {
            # Para trocar de pasta, o comando claude precisa esquecer o registro antigo antes.
            if ($situacao -eq 11) { & $Claude plugin marketplace remove $nomeMercado }
            & $Claude plugin marketplace add $Raiz
            $deuCerto = $LASTEXITCODE -eq 0
            foreach ($plugin in $dadosMercado.plugins) {
                if (-not $deuCerto) { break }
                & $Claude plugin install "$($plugin.name)@$nomeMercado" --scope user
                $deuCerto = $LASTEXITCODE -eq 0
            }
            if ($deuCerto) { Show-Ok 'plugin instalado (vale nas sessões novas).' }
            else { Add-Pendencia 'O comando claude não instalou o plugin. Veja a mensagem acima e o passo 3.1 do guia.' }
        } else {
            Write-Host '  Sem o comando claude, o registro vai direto no arquivo %USERPROFILE%\.claude\settings.json'
            Write-Host '  (uma cópia do atual é guardada). Feche o app do Claude agora, para ele não desfazer a mudança.'
            $null = Read-Host '  Aperte Enter quando fechar'
            & $Python $Registrador registrar
            if ($LASTEXITCODE -ne 0) { Add-Pendencia 'O plugin não foi registrado: veja a mensagem acima.' }
        }
    }
}
Write-Host '  A skill da rotina (.claude\skills) já vem na pasta: abra o Claude Code nela.'

Show-Titulo '8/8 Atalho na Área de Trabalho'
$Atalho = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Painel do Gabinete.lnk'
if ($Simular) {
    Show-Simulacao 'perguntar e criar o atalho "Painel do Gabinete" para o iniciar-painel.cmd'
} elseif (Read-SimNao 'Criar (ou atualizar) o atalho "Painel do Gabinete"?') {
    try {
        $link = (New-Object -ComObject WScript.Shell).CreateShortcut($Atalho)
        $link.TargetPath = Join-Path $Raiz 'iniciar-painel.cmd'
        $link.WorkingDirectory = $Raiz
        $link.Save()
        Show-Ok 'atalho criado.'
    } catch {
        Add-Pendencia 'Não consegui criar o atalho. Crie à mão (passo do guia).'
    }
}

Show-Titulo 'O que só você pode fazer (detalhes em docs\instalacao-novo-computador.md)'
Write-Host '  1. No Chrome, instalar a extensão Playwright Extension:'
Write-Host '     https://chromewebstore.google.com/detail/mmlmfjhmonkocbjadbfplnigmagldckm'
Write-Host '  2. No mesmo perfil, instalar a extensão Claude:'
Write-Host '     https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn'
Write-Host '  3. Ver o nome do perfil em chrome://version e conferir perfil_chrome e .mcp.json.'
Write-Host '  4. Preencher config\acessos.local.json.'
Write-Host '  5. Salvar você mesmo a senha do TJPR no Chrome e entrar no Claude.'

Write-Host ''
if ($Simular) {
    Write-Host 'Fim da simulação: nada foi alterado.' -ForegroundColor Yellow
} elseif ($Pendencias.Count -eq 0) {
    Write-Host 'Instalação concluída.' -ForegroundColor Green
} else {
    Write-Host "Instalação concluída com $($Pendencias.Count) pendência(s):" -ForegroundColor Yellow
    foreach ($item in $Pendencias) { Write-Host "  - $item" }
}
exit 0
