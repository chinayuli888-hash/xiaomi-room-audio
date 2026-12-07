Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"
!include "x64.nsh"

!define DISPLAY_NAME "小米全屋播放"
!define MENU_NAME "小米全屋播放（免驱试用）"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\XiaomiRoomAudioNativeCandidate"
Name "${DISPLAY_NAME} 1.0.0 RC2 免驱试用"
OutFile "${OUTPUT_EXE}"
InstallDir "$LOCALAPPDATA\Programs\Xiaomi Room Audio Native"
InstallDirRegKey HKCU "${UNINSTALL_KEY}" "InstallLocation"
VIProductVersion "1.0.0.2"
VIAddVersionKey /LANG=2052 "ProductName" "${DISPLAY_NAME}"
VIAddVersionKey /LANG=2052 "FileDescription" "${DISPLAY_NAME} 发行候选安装程序"
VIAddVersionKey /LANG=2052 "CompanyName" "小米全屋播放开源项目（非官方）"
VIAddVersionKey /LANG=2052 "FileVersion" "1.0.0-rc.2"
VIAddVersionKey /LANG=2052 "LegalCopyright" "GPL-3.0-only project and respective third-party owners"

!define MUI_ICON "..\room_audio.ico"
!define MUI_UNICON "..\room_audio.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\RoomAudio.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_RUN_TEXT "启动小米全屋播放"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "license-notice.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
    SetShellVarContext current
    SetRegView 64
    ${IfNot} ${IsNativeAMD64}
    ${OrIfNot} ${AtLeastWin10}
        MessageBox MB_ICONSTOP|MB_OK "需要 Windows 10 22H2 或更新版本，以及 x64 电脑。"
        SetErrorLevel 2
        Abort
    ${EndIf}
    ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
    ${If} $0 < 19045
        MessageBox MB_ICONSTOP|MB_OK "需要 Windows 10 22H2 或更新版本。"
        SetErrorLevel 2
        Abort
    ${EndIf}
FunctionEnd

Function RequireUnusedApp
    System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "Local\RoomAudio.Windows.MediaRoute") p.r0'
    ${If} $0 P<> 0
        System::Call 'kernel32::CloseHandle(p r0)'
        MessageBox MB_ICONEXCLAMATION|MB_OK "请先在小米全屋播放里点击「退出」，再更新。"
        SetErrorLevel 3
        Abort
    ${EndIf}
FunctionEnd

Section "应用"
    ReadRegStr $1 HKCU "${UNINSTALL_KEY}" "InstallLocation"
    ${If} $1 != ""
        ${If} $INSTDIR != $1
            MessageBox MB_ICONEXCLAMATION|MB_OK "请在原目录更新，或先卸载旧候选版。"
            SetErrorLevel 4
            Abort
        ${EndIf}
        Call RequireUnusedApp
    ${Else}
        IfFileExists "$INSTDIR\*.*" 0 new_directory
        MessageBox MB_ICONEXCLAMATION|MB_OK "安装目录已有文件，请选择一个新的目录。"
        SetErrorLevel 4
        Abort
    ${EndIf}
    new_directory:
    SetOutPath "$INSTDIR"
    File /r "${STAGE_DIR}\*.*"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${DISPLAY_NAME} 1.0.0 RC2 免驱试用"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "1.0.0-rc.2"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "小米全屋播放开源项目（非官方）"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\RoomAudio.exe"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
    CreateDirectory "$SMPROGRAMS\${MENU_NAME}"
    CreateShortcut "$SMPROGRAMS\${MENU_NAME}\${DISPLAY_NAME}.lnk" "$INSTDIR\RoomAudio.exe"
    CreateShortcut "$SMPROGRAMS\${MENU_NAME}\使用说明.lnk" "$WINDIR\notepad.exe" '$\"$INSTDIR\USAGE.md$\"'
SectionEnd

Function un.onInit
    SetShellVarContext current
    SetRegView 64
    System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "Local\RoomAudio.Windows.MediaRoute") p.r0'
    ${If} $0 P<> 0
        System::Call 'kernel32::CloseHandle(p r0)'
        MessageBox MB_ICONEXCLAMATION|MB_OK "请先在小米全屋播放里点击「退出」，再卸载。"
        SetErrorLevel 3
        Abort
    ${EndIf}
FunctionEnd

Section "Uninstall"
    !include "${REMOVE_LIST}"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
    Delete "$SMPROGRAMS\${MENU_NAME}\${DISPLAY_NAME}.lnk"
    Delete "$SMPROGRAMS\${MENU_NAME}\使用说明.lnk"
    RMDir "$SMPROGRAMS\${MENU_NAME}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
