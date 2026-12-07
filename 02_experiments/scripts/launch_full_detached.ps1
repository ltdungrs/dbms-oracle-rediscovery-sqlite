# F41 DV4: launch full_driver.py run DETACHED via Win32_Process.Create (parent = WMI provider host, so the driver is
# outside the launching shell's job object and survives the agent's exit).
# Resume 2026-12-02: launches pythonw.exe launch_nowindow.py (no console at all) instead of "cmd.exe /c ... python.exe",
# because the old visible console was hosted by Windows Terminal and closing that window killed the whole tree.
# launch_nowindow.py starts the driver with CREATE_NO_WINDOW; stdout/stderr -> raw/_full_dv4_stdout.txt; the driver PID
# is written by the driver to raw/FULL_DV4_driver.pid and by the launcher to raw/FULL_DV4_launches.txt.
$scripts = Split-Path -Parent $MyInvocation.MyCommand.Path
$topic = Split-Path -Parent (Split-Path -Parent $scripts)
$pyw = Join-Path $topic "tools\venv\Scripts\pythonw.exe"
$cmd = "`"$pyw`" -I `"$(Join-Path $scripts 'launch_nowindow.py')`""
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $scripts }
"ReturnValue=$($r.ReturnValue) launcher_pid=$($r.ProcessId) launched_utc=$((Get-Date).ToUniversalTime().ToString('o'))"
