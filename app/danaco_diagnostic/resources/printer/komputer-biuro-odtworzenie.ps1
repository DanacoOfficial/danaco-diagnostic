# Odtworzenie ustawień komputera biurowego dla drukarki HP po reinstalacji Windows.
# Uruchamiać w PowerShell jako administrator, w sesji odblokowanej przez Danaco Official.
# Hasła kont i klucz publiczny SFTP podaje się plikami (nie są zapisane w skrypcie):
#   -SkanyPasswordFile, -BackupPasswordFile (pliki z jedną linią), -BackupPublicKeyFile (backup-sftp.key.pub).
# Źródło wartości: serwer danaco-server, /etc/danaco/secrets/hp-printer/ (backup-account.password, backup-sftp.key.pub);
# hasło konta `skany` jest zapisane w drukarce (Szybki zestaw „Skan na pulpit”) i po reinstalacji trzeba je ustawić nowe i
# wpisać w tym zestawie (Konfiguracja > Skanowanie > Skanuj do folderu sieciowego > Szybkie zestawy).
param(
  [Parameter(Mandatory)] [string]$SkanyPasswordFile,
  [Parameter(Mandatory)] [string]$BackupPasswordFile,
  [Parameter(Mandatory)] [string]$BackupPublicKeyFile,
  [string]$PrinterIp = '192.168.137.102',
  [string]$TunnelIp = '10.77.0.10',
  [string[]]$AllowedServers = @('10.77.0.1','10.77.0.2')
)
$ErrorActionPreference = 'Stop'
function Log($t){ "$((Get-Date).ToString('HH:mm:ss')) $t" }

function Ensure-LocalUser($name,$passFile,$desc){
  $pw = (Get-Content $passFile -Raw).Trim(); $sec = ConvertTo-SecureString $pw -AsPlainText -Force
  if(Get-LocalUser -Name $name -ErrorAction SilentlyContinue){ Set-LocalUser -Name $name -Password $sec }
  else { New-LocalUser -Name $name -Password $sec -PasswordNeverExpires -UserMayNotChangePassword -Description $desc | Out-Null }
  $k='HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
  New-Item -Path $k -Force | Out-Null; New-ItemProperty -Path $k -Name $name -Value 0 -PropertyType DWord -Force | Out-Null
  Log "konto $name gotowe"
}

# 1. Konta lokalne (ukryte na ekranie logowania)
Ensure-LocalUser 'skany' $SkanyPasswordFile 'Zapis skanow z drukarki HP'
Ensure-LocalUser 'hpbackup' $BackupPasswordFile 'Kopia konfiguracji drukarki HP'

# 2. Udział Skany (folder na pulpicie użytkownika)
$scanDir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Skany z drukarki'
New-Item -ItemType Directory -Force -Path $scanDir | Out-Null
icacls $scanDir /grant "skany:(OI)(CI)M" /T /C | Out-Null
if(Get-SmbShare -Name 'Skany' -ErrorAction SilentlyContinue){ Remove-SmbShare -Name 'Skany' -Force }
New-SmbShare -Name 'Skany' -Path $scanDir -ChangeAccess 'skany' -FullAccess 'Administratorzy' -Description 'Skany z drukarki HP' | Out-Null
Log "udzial Skany -> $scanDir"

# 3. Udział HPBackup (kopie konfiguracji) i katalog SFTP w chroot
$root = 'C:\ProgramData\HPPrinterBackup'; $files = "$root\files"
New-Item -ItemType Directory -Force -Path $files | Out-Null
icacls $root /inheritance:r | Out-Null
icacls $root /grant:r 'SYSTEM:(OI)(CI)F' 'Administratorzy:(OI)(CI)F' 'hpbackup:(RX)' | Out-Null
icacls $files /inheritance:r | Out-Null
icacls $files /grant:r 'SYSTEM:(OI)(CI)F' 'Administratorzy:(OI)(CI)F' 'hpbackup:(OI)(CI)M' | Out-Null
if(Get-SmbShare -Name 'HPBackup' -ErrorAction SilentlyContinue){ Remove-SmbShare -Name 'HPBackup' -Force }
New-SmbShare -Name 'HPBackup' -Path $files -ChangeAccess 'hpbackup' -FullAccess 'Administratorzy' -Description 'Kopia konfiguracji drukarki HP' | Out-Null
Log "udzial HPBackup -> $files"

# 4. Zapora: SMB tylko w sieci prywatnej drukarki jest domyślnie włączony; reguły tunelu dla EWS i IPP tylko od serwerów
foreach($r in @(@{n='Danaco: drukarka HP przez tunel';p=8080},@{n='Danaco: drukarka HP IPP przez tunel';p=631})){
  if(Get-NetFirewallRule -DisplayName $r.n -ErrorAction SilentlyContinue){ Remove-NetFirewallRule -DisplayName $r.n }
  New-NetFirewallRule -DisplayName $r.n -Direction Inbound -Action Allow -Protocol TCP -LocalPort $r.p -LocalAddress $TunnelIp -RemoteAddress $AllowedServers -Profile Any | Out-Null
  Log "zapora: $($r.n) port $($r.p)"
}

# 5. Przekierowania portów (netsh portproxy; usługa iphlpsvc musi działać)
Set-Service iphlpsvc -StartupType Automatic; Start-Service iphlpsvc
netsh interface portproxy delete v4tov4 listenaddress=$TunnelIp listenport=8080 | Out-Null
netsh interface portproxy delete v4tov4 listenaddress=$TunnelIp listenport=631 | Out-Null
netsh interface portproxy add v4tov4 listenaddress=$TunnelIp listenport=8080 connectaddress=$PrinterIp connectport=80
netsh interface portproxy add v4tov4 listenaddress=$TunnelIp listenport=631 connectaddress=$PrinterIp connectport=631
Log 'przekierowania 8080 i 631 ustawione'

# 6. SFTP tylko dla konta hpbackup (klucz publiczny z serwera, chroot, bez powłoki)
$kf = 'C:\ProgramData\ssh\hpbackup_authorized_keys'
Copy-Item $BackupPublicKeyFile $kf -Force
icacls $kf /inheritance:r | Out-Null
icacls $kf /grant:r 'SYSTEM:F' 'Administratorzy:F' 'hpbackup:R' | Out-Null
$cfg = 'C:\ProgramData\ssh\sshd_config'; $txt = Get-Content $cfg -Raw
if($txt -notmatch 'Match User hpbackup'){
  Add-Content -Path $cfg -Encoding ASCII -Value "`r`nMatch User hpbackup`r`n    AuthorizedKeysFile C:/ProgramData/ssh/hpbackup_authorized_keys`r`n    ForceCommand internal-sftp`r`n    ChrootDirectory C:/ProgramData/HPPrinterBackup`r`n    AllowTcpForwarding no`r`n    X11Forwarding no`r`n    PermitTTY no`r`n"
}
& 'C:\Windows\System32\OpenSSH\sshd.exe' -t
if($LASTEXITCODE -ne 0){ throw 'sshd -t zgłosił błąd; nie restartuję usługi' }
Restart-Service sshd
Log 'sshd zrestartowany'

Log 'GOTOWE. Reczne kroki: (1) Udostepnianie polaczenia internetowego (ICS) na karcie do drukarki, adres komputera 192.168.137.1; (2) profil sieci tej karty = Prywatna; (3) tunel WireGuard danaco-vrack (10.77.0.10); (4) nowe haslo konta skany wpisac w Szybkim zestawie Skan na pulpit; (5) test: Diagnostic > Drukarka > Stan.'
