; makensis -DROOT=... -DINST=... -DOUT=... -DVERSION=... installer.nsi  (packaging/build.sh shuni chaqiradi)
Unicode true
!include MUI2.nsh
Name "Ofis Nazorat"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\OfisNazorat"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "${ROOT}/assets/icon.ico"
!define MUI_UNICON "${ROOT}/assets/icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\OfisNazorat.exe"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
; NSIS bilan kelgan Uzbek tilida kodlash va imlo xatolari bor, shuning uchun tuzatilgan nusxa ishlatiladi
!insertmacro MUI_LANGUAGEEX "${ROOT}/packaging/lang" "Uzbek"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Ofis Nazorat"
VIAddVersionKey "FileDescription" "Ofis Nazorat"
VIAddVersionKey "FileVersion" "${VERSION}"
!define UK "Software\Microsoft\Windows\CurrentVersion\Uninstall\OfisNazorat"
Section
  ; faqat o'z papkalarimiz yangilanadi, xodimlar bazasi alohida joyda (LOCALAPPDATA\OfisNazoratData) turadi
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR"
  File /r "${INST}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\Ofis Nazorat.lnk" "$INSTDIR\OfisNazorat.exe"
  CreateShortCut "$SMPROGRAMS\Ofis Nazorat.lnk" "$INSTDIR\OfisNazorat.exe"
  WriteRegStr HKCU "${UK}" "DisplayName" "Ofis Nazorat"
  WriteRegStr HKCU "${UK}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UK}" "DisplayIcon" "$INSTDIR\OfisNazorat.exe"
  WriteRegStr HKCU "${UK}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\OfisNazorat.exe"
  Delete "$INSTDIR\LITSENZIYALAR.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\Ofis Nazorat.lnk"
  Delete "$SMPROGRAMS\Ofis Nazorat.lnk"
  DeleteRegKey HKCU "${UK}"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "OfisNazorat"
SectionEnd
