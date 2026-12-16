; FreeFall installer. One double-click: no questions, no admin prompt, then the bubble appears.
; Build:  makensis installer.nsi     (after PyInstaller has filled dist\FreeFall)
Unicode true
!define APP       "FreeFall"
!define VERSION   "0.3.1"
!define PUBLISHER "RandoTechNerd"
!define SRC       "dist\FreeFall"
!define UNKEY     "Software\Microsoft\Windows\CurrentVersion\Uninstall\FreeFall"

Name "${APP}"
OutFile "dist\FreeFall-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\FreeFall"
RequestExecutionLevel user          ; installs for the current person only, so Windows never asks for an administrator
SetCompressor /SOLID lzma
Icon "bubble.ico"
UninstallIcon "bubble.ico"
BrandingText "FreeFall by RandoTechNerd"
Caption "Installing FreeFall"
ShowInstDetails nevershow
ShowUninstDetails nevershow
AutoCloseWindow true
ManifestDPIAware true

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "FreeFall installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "RandoTechNerd"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Install"
  ; an older copy may be running (the steerer and its lens are the same exe): close it first
  nsExec::Exec 'taskkill /F /IM FreeFall.exe'
  Pop $0
  Sleep 1500
  nsExec::Exec 'taskkill /F /IM FreeFall.exe'   ; once more: the lens restarts itself if only the steerer went first
  Pop $0
  Sleep 1500

  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall FreeFall.exe"

  CreateShortcut "$SMPROGRAMS\FreeFall.lnk" "$INSTDIR\FreeFall.exe"
  CreateShortcut "$DESKTOP\FreeFall.lnk" "$INSTDIR\FreeFall.exe"

  ; Settings > Apps > Installed apps
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "FreeFall"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" '"$INSTDIR\FreeFall.exe"'
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall FreeFall.exe"'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1

  Exec '"$INSTDIR\FreeFall.exe"'
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM FreeFall.exe'
  Pop $0
  Sleep 900
  Delete "$SMPROGRAMS\FreeFall.lnk"
  Delete "$DESKTOP\FreeFall.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
