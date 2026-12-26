; Bubbl installer. One double-click: no questions, no admin prompt, then the bubble appears.
; Build:  makensis installer.nsi     (after PyInstaller has filled dist\Bubbl)
Unicode true
; /DBETA makes the beta: an app of its own beside the full release, which it never closes, replaces or changes.
!ifdef BETA
  !define APP     "Bubbl beta"
  !define SETUP   "Bubbl-beta-Setup.exe"
!else
  !define APP     "Bubbl"
  !define SETUP   "Bubbl-Setup.exe"
!endif
!define VERSION   "0.4.3"
!define PUBLISHER "RandoTechNerd"
!define SRC       "dist\${APP}"
!define UNKEY     "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP}"

Name "${APP}"
OutFile "dist\${SETUP}"
InstallDir "$LOCALAPPDATA\Programs\${APP}"
RequestExecutionLevel user          ; installs for the current person only, so Windows never asks for an administrator
SetCompressor /SOLID lzma
Icon "bubble.ico"
UninstallIcon "bubble.ico"
BrandingText "Bubbl by RandoTechNerd"
Caption "Installing ${APP}"
ShowInstDetails nevershow
ShowUninstDetails nevershow
AutoCloseWindow true
ManifestDPIAware true

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "${APP} installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "RandoTechNerd"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Install"
  ; an older copy may be running (the steerer and its lens are the same exe): close it first
  nsExec::Exec 'taskkill /F /IM "${APP}.exe"'
  Pop $0
!ifndef BETA
  nsExec::Exec 'taskkill /F /IM FreeFall.exe'   ; Bubbl was FreeFall: the old copy holds the same port and would keep Bubbl from starting
  Pop $0
!endif
  Sleep 1500
  nsExec::Exec 'taskkill /F /IM "${APP}.exe"'   ; once more: the lens restarts itself if only the steerer went first
  Pop $0
  Sleep 1500

!ifndef BETA
  Delete "$SMPROGRAMS\FreeFall.lnk"   ; the old FreeFall shortcuts would start the old copy again
  Delete "$DESKTOP\FreeFall.lnk"
!endif
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall ${APP}.exe"

  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${APP}.exe"
  CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\${APP}.exe"

  ; Settings > Apps > Installed apps
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" '"$INSTDIR\${APP}.exe"'
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall ${APP}.exe"'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1

  Exec '"$INSTDIR\${APP}.exe"'
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM "${APP}.exe"'
  Pop $0
  Sleep 900
  Delete "$SMPROGRAMS\${APP}.lnk"
  Delete "$DESKTOP\${APP}.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
