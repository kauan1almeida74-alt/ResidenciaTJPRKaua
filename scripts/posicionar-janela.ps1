# Move a janela do Chrome cujo título contém -Titulo para a tela pedida e maximiza.
# Com um monitor só, "secundaria" fica na principal. Uso: -Titulo "Planilha" -Tela secundaria
param(
  [Parameter(Mandatory = $true)][string]$Titulo,
  [ValidateSet('principal', 'secundaria')][string]$Tela = 'principal'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class JanelaGabinete {
  delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int hh, uint f);
  public static List<IntPtr> Procurar(string trecho) {
    var achadas = new List<IntPtr>();
    EnumWindows((h, p) => {
      if (!IsWindowVisible(h)) return true;
      var c = new StringBuilder(256); GetClassName(h, c, 256);
      if (c.ToString() != "Chrome_WidgetWin_1") return true;
      var t = new StringBuilder(512); GetWindowText(h, t, 512);
      if (t.ToString().IndexOf(trecho, StringComparison.OrdinalIgnoreCase) >= 0) achadas.Add(h);
      return true;
    }, IntPtr.Zero);
    return achadas;
  }
}
'@
$telas = [System.Windows.Forms.Screen]::AllScreens
$principal = $telas | Where-Object Primary | Select-Object -First 1
$destino = $principal
if ($Tela -eq 'secundaria') {
  $outra = $telas | Where-Object { -not $_.Primary } | Select-Object -First 1
  if ($outra) { $destino = $outra } else { "um monitor: janela fica na principal" }
}
$janelas = [JanelaGabinete]::Procurar($Titulo)
if ($janelas.Count -eq 0) { "janela nao encontrada"; exit 1 }
$h = $janelas[0]
$area = $destino.WorkingArea
[void][JanelaGabinete]::ShowWindow($h, 9)
[void][JanelaGabinete]::SetWindowPos($h, [IntPtr]::Zero, $area.X, $area.Y, $area.Width, $area.Height, 0x0040)
[void][JanelaGabinete]::ShowWindow($h, 3)
"ok: janela movida para $($destino.DeviceName)"
