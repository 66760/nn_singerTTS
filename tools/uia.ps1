param(
    [Parameter(Mandatory = $true)][long]$Hwnd,
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$Action = 'bounds'
)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
try {
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Hwnd)
    if ($null -eq $root) { Write-Output 'NOT_FOUND'; exit 2 }
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $Name)
    $el = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
    if ($null -eq $el) { Write-Output 'NOT_FOUND'; exit 2 }
    if ($Action -eq 'invoke') {
        $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        if ($null -eq $p) { Write-Output 'NO_INVOKE'; exit 3 }
        $p.Invoke()
        Write-Output 'INVOKED'
    } else {
        $r = $el.Current.BoundingRectangle
        Write-Output ("FOUND {0} {1} {2} {3} {4}" -f [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $el.Current.IsEnabled)
    }
} catch {
    Write-Output ("ERROR " + $_.Exception.Message)
    exit 4
}
