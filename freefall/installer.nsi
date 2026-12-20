; Bubbl installer. One double-click: no questions, no admin prompt, then the bubble appears.
; Build:  makensis installer.nsi     (after PyInstaller has filled dist\Bubbl)
Unicode true
!define APP       "Bubbl"
!define VERSION   "0.4.2"
!define PUBLISHER "RandoTechNerd"
!define SRC       "dist\Bubbl"
!define UNKEY     "Software\Microsoft\Windows\CurrentVersion\Uninstall\Bubbl"

Name "${APP}"
OutFile "dist\Bubbl-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Bubbl"
RequestExecutionLevel user          ; installs for the current person only, so Windows never asks for an administrator
SetCompressor /SOLID lzma
Icon "bubble.ico"
UninstallIcon "bubble.ico"
BrandingText "Bubbl by RandoTechNerd"
Caption "Installing Bubbl"
ShowInstDetails nevershow
ShowUninstDetails nevershow
AutoCloseWindow true
ManifestDPIAware true

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "Bubbl installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "RandoTechNerd"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Install"
  ; an older copy may be running (the steerer and its lens are the same exe): close it first
  nsExec::Exec 'taskkill /F /IM Bubbl.exe'
  Pop $0
  nsExec::Exec 'taskkill /F /IM FreeFall.exe'   ; Bubbl was FreeFall: the old copy holds the same port and would keep Bubbl from starting
  Pop $0
  Sleep 1500
  nsExec::Exec 'taskkill /F /IM Bubbl.exe'   ; once more: the lens restarts itself if only the steerer went first
  Pop $0
  Sleep 1500

  Delete "$SMPROGRAMS\FreeFall.lnk"   ; the old FreeFall shortcuts would start the old copy again
  Delete "$DESKTOP\FreeFall.lnk"
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall Bubbl.exe"

  CreateShortcut "$SMPROGRAMS\Bubbl.lnk" "$INSTDIR\Bubbl.exe"
  CreateShortcut "$DESKTOP\Bubbl.lnk" "$INSTDIR\Bubbl.exe"

  ; Settings > Apps > Installed apps
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "Bubbl"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" '"$INSTDIR\Bubbl.exe"'
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall Bubbl.exe"'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1

  Exec '"$INSTDIR\Bubbl.exe"'
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM Bubbl.exe'
  Pop $0
  Sleep 900
  Delete "$SMPROGRAMS\Bubbl.lnk"
  Delete "$DESKTOP\Bubbl.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
