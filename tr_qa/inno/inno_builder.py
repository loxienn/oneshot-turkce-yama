"""Shared Inno Setup 6 script generator & PE/self-test verification utilities."""
from pathlib import Path
import hashlib
import math
import os
import shutil
import struct
import subprocess
import time
from collections import Counter


def find_iscc() -> Path:
    candidates = [
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Inno Setup 6/ISCC.exe',
        Path(r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'),
        Path(r'C:\Program Files\Inno Setup 6\ISCC.exe'),
    ]
    which = shutil.which('ISCC')
    if which:
        candidates.insert(0, Path(which))
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError('Inno Setup 6 (ISCC.exe) bulunamadı.')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def pe_report(exe_path: Path) -> dict:
    b = exe_path.read_bytes()
    def ent(data: bytes) -> float:
        if not data:
            return 0.0
        c = Counter(data)
        n = len(data)
        return round(-sum((v / n) * math.log2(v / n) for v in c.values()), 4)
    pe_off = struct.unpack_from('<I', b, 0x3C)[0]
    machine, nsec, ts, _, _, opt_sz, chars = struct.unpack_from('<HHIIIHH', b, pe_off + 4)
    magic = struct.unpack_from('<H', b, pe_off + 24)[0]
    dd_off = pe_off + 24 + (96 if magic == 0x10B else 112)
    rsrc_rva, rsrc_sz = struct.unpack_from('<II', b, dd_off + 2 * 8)
    clr_rva, clr_sz = struct.unpack_from('<II', b, dd_off + 14 * 8)
    sec_start = pe_off + 24 + opt_sz
    sections = {}
    last_end = 0
    for i in range(nsec):
        off = sec_start + i * 40
        sname = b[off:off + 8].rstrip(b'\x00').decode('ascii', 'replace')
        vsize, vrva, rsize, roff = struct.unpack_from('<IIII', b, off + 8)
        sections[sname] = {'raw_size': rsize, 'entropy': ent(b[roff:roff + rsize])}
        last_end = max(last_end, roff + rsize)
    overlay_sz = max(0, len(b) - last_end)
    return {
        'size': len(b),
        'has_clr_dotnet': clr_rva != 0,
        'rsrc_size': rsrc_sz,
        'overlay_size': overlay_sz,
        'sections': sections,
    }


def _pas_escape(s: str) -> str:
    return s.replace("'", "''")


def build_classic_iss(
    source_dir: Path,
    out_dir: Path,
    output_base_filename: str,
    icon_path: Path,
    payload: list,
    checks: list,
    app_version: str = '1.0.1',
) -> str:
    """Generate clean Inno Setup 6 .iss script for Classic OneShot (Steam build 15977536)."""
    files_lines = []
    for rel in payload:
        src = str((source_dir / rel).resolve())
        dest_sub = rel.parent.as_posix().replace('/', '\\')
        dest = '{app}' if not dest_sub or dest_sub == '.' else f'{{app}}\\{dest_sub}'
        files_lines.append(
            f'Source: "{src}"; DestDir: "{dest}"; Flags: ignoreversion'
        )
    files_block = '\n'.join(files_lines)

    # Generate clean SHA-256 verification list (all 70 Steam source checks)
    check_calls = []
    for expected_hash, rel_posix in checks:
        rel_win = rel_posix.replace('/', '\\')
        check_calls.append(
            f"  if not CheckSourceHash(Dir, '{_pas_escape(rel_win)}', '{expected_hash}') then Exit;"
        )
    checks_code = '\n'.join(check_calls)

    return f'''; OneShot (2016) Türkçe Yama Kurucusu — Inno Setup 6
#define MyAppName "OneShot Türkçe Yama"
#define MyAppVersion "{app_version}"
#define MyAppPublisher "OneShot Türkçe Yama"

[Setup]
AppId={{{{8A9D5C31-4B27-4F92-9E15-21C7F4A15977}}
AppName={{#MyAppName}}
AppVersion={{#MyAppVersion}}
AppVerName={{#MyAppName}} v{{#MyAppVersion}}
AppPublisher={{#MyAppPublisher}}
DefaultDirName={{code:GetDefaultGameDir}}
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=no
DisableWelcomePage=no
DirExistsWarning=no
AppendDefaultDirName=no
CreateUninstallRegKey=yes
UninstallDisplayName={{#MyAppName}}
UninstallDisplayIcon={{app}}\\oneshot.exe
UninstallFilesDir={{app}}\\.oneshot-tr-backup\\uninstaller
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
CloseApplications=yes
CloseApplicationsFilter=oneshot.exe,steamshim.exe
RestartApplications=no
Compression=zip/9
SolidCompression=no
WizardStyle=modern
SetupIconFile={str(icon_path.resolve())}
OutputDir={str(out_dir.resolve())}
OutputBaseFilename={output_base_filename}
VersionInfoVersion={app_version}.0
VersionInfoCompany={{#MyAppPublisher}}
VersionInfoDescription=OneShot (2016 PC) Türkçe Yama Kurucusu
VersionInfoProductName={{#MyAppName}}
VersionInfoProductVersion={app_version}.0
VersionInfoCopyright=OneShot Türkçe Yama v{app_version}
UsePreviousAppDir=no
AllowNoIcons=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"

[Messages]
turkish.WelcomeLabel1=OneShot Türkçe Yama Kurucusu
turkish.WelcomeLabel2=Bu kurucu OneShot (2016 Steam sürümü) için Türkçe yamayı kurar.%n%nKurulumdan önce oyun açıksa kapatın. Kurulum tamamlandıktan sonra oyun ayarlarından Türkçe dilini seçebilirsiniz.%n%nYamayı istediğiniz zaman Windows Ayarlar > Uygulamalar bölümünden temiz biçimde kaldırabilirsiniz.
turkish.SelectDirDesc=Normal OneShot Steam oyun klasörünü seçin.
turkish.SelectDirLabel3=Kurucu Steam kütüphanelerinde OneShot klasörünü otomatik arar. Farklı bir yerdeyse Gözat düğmesiyle seçebilirsiniz.
turkish.FinishedLabel=OneShot Türkçe yama başarıyla kuruldu.%n%nOyunu Steam üzerinden açıp Ayarlar bölümünden Türkçe dilini seçebilirsiniz.

[Files]
{files_block}

[Code]
var
  DetectedGameDir: String;
  DetectionDone: Boolean;

function UnescapeVdfPath(const S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '\\\\', '\\', True);
  StringChangeEx(Result, '/', '\\', True);
end;

function ExtractQuotedValue(const Line, Key: String; var OutVal: String): Boolean;
var
  P, Q1, Q2: Integer;
  Rest: String;
begin
  Result := False;
  OutVal := '';
  P := Pos('"' + Key + '"', LowerCase(Line));
  if P = 0 then Exit;
  Rest := Copy(Line, P + Length(Key) + 2, MaxInt);
  Q1 := Pos('"', Rest);
  if Q1 = 0 then Exit;
  Rest := Copy(Rest, Q1 + 1, MaxInt);
  Q2 := Pos('"', Rest);
  if Q2 = 0 then Exit;
  OutVal := Copy(Rest, 1, Q2 - 1);
  Result := OutVal <> '';
end;

function TryFindInLibrary(const LibPath: String; var GameDir: String): Boolean;
var
  SteamApps, Manifest, InstallDir, Candidate: String;
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := False;
  SteamApps := AddBackslash(LibPath) + 'steamapps';
  Manifest := SteamApps + '\\appmanifest_420530.acf';
  if not FileExists(Manifest) then Exit;
  if not LoadStringsFromFile(Manifest, Lines) then Exit;
  for I := 0 to GetArrayLength(Lines) - 1 do
  begin
    if ExtractQuotedValue(Lines[I], 'installdir', InstallDir) then
    begin
      if (Pos('\\', InstallDir) = 0) and (Pos('/', InstallDir) = 0) and (Pos('..', InstallDir) = 0) then
      begin
        Candidate := SteamApps + '\\common\\' + InstallDir;
        if FileExists(Candidate + '\\oneshot.exe') and FileExists(Candidate + '\\Data\\xScripts.rxdata') then
        begin
          GameDir := Candidate;
          Result := True;
          Exit;
        end;
      end;
    end;
  end;
end;

function DetectSteamGameDir: String;
var
  Roots: array[0..3] of String;
  RootCount, I, J: Integer;
  Val, VdfPath, LibPath, Found: String;
  Lines: TArrayOfString;
begin
  Result := ExpandConstant('{{commonpf32}}\\Steam\\steamapps\\common\\OneShot');
  RootCount := 0;
  if RegQueryStringValue(HKCU, 'Software\\Valve\\Steam', 'SteamPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  if RegQueryStringValue(HKLM, 'SOFTWARE\\WOW6432Node\\Valve\\Steam', 'InstallPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  if RegQueryStringValue(HKLM, 'SOFTWARE\\Valve\\Steam', 'InstallPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  Roots[RootCount] := ExpandConstant('{{commonpf32}}\\Steam');
  Inc(RootCount);

  for I := 0 to RootCount - 1 do
  begin
    if TryFindInLibrary(Roots[I], Found) then
    begin
      Result := Found;
      Exit;
    end;
    VdfPath := AddBackslash(Roots[I]) + 'steamapps\\libraryfolders.vdf';
    if FileExists(VdfPath) and LoadStringsFromFile(VdfPath, Lines) then
    begin
      for J := 0 to GetArrayLength(Lines) - 1 do
      begin
        if ExtractQuotedValue(Lines[J], 'path', LibPath) then
        begin
          if TryFindInLibrary(UnescapeVdfPath(LibPath), Found) then
          begin
            Result := Found;
            Exit;
          end;
        end;
      end;
    end;
  end;
end;

function GetDefaultGameDir(Param: String): String;
begin
  if not DetectionDone then
  begin
    DetectedGameDir := DetectSteamGameDir;
    DetectionDone := True;
  end;
  Result := DetectedGameDir;
end;

function CheckSourceHash(const Root, RelPath, ExpectedHash: String): Boolean;
var
  FullPath, Actual: String;
begin
  Result := False;
  FullPath := AddBackslash(Root) + RelPath;
  if not FileExists(FullPath) then
  begin
    if not WizardSilent then
      MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor (eksik dosya): ' + RelPath, mbError, MB_OK);
    Exit;
  end;
  Actual := LowerCase(GetSHA256OfFile(FullPath));
  if Actual <> ExpectedHash then
  begin
    if not WizardSilent then
      MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor: ' + RelPath, mbError, MB_OK);
    Exit;
  end;
  Result := True;
end;

function CheckFolderWritable(const Dir: String): Boolean;
var
  Probe: String;
begin
  Result := False;
  Probe := AddBackslash(Dir) + '.oneshot-tr-write-check.tmp';
  if SaveStringToFile(Probe, 'ok', False) then
  begin
    DeleteFile(Probe);
    Result := True;
  end;
end;

function ValidateTargetDir(const Dir: String): Boolean;
begin
  Result := False;
  if FileExists(AddBackslash(Dir) + 'OneShotMG.exe') and not FileExists(AddBackslash(Dir) + 'oneshot.exe') then
  begin
    if not WizardSilent then
      MsgBox('Seçilen klasör World Machine Edition sürümüne ait. Lütfen normal OneShot Steam klasörünü seçin veya WME kurucusunu kullanın.', mbError, MB_OK);
    Exit;
  end;
  if (not FileExists(AddBackslash(Dir) + 'oneshot.exe')) or (not FileExists(AddBackslash(Dir) + 'Data\\xScripts.rxdata')) then
  begin
    if not WizardSilent then
      MsgBox('Normal OneShot Steam oyun klasörünü seçin (oneshot.exe ve Data\\xScripts.rxdata bulunamadı).', mbError, MB_OK);
    Exit;
  end;
  if (not FileExists(AddBackslash(Dir) + 'Languages\\language_fonts.ini'))
     or (not FileExists(AddBackslash(Dir) + 'Languages\\internal\\language_fonts.ini'))
     or (not FileExists(AddBackslash(Dir) + 'Languages\\internal\\language_sizes.ini')) then
  begin
    if not WizardSilent then
      MsgBox('Yazı tipi yapılandırma dosyaları (language_fonts.ini / language_sizes.ini) bulunamadı.', mbError, MB_OK);
    Exit;
  end;
  if not CheckFolderWritable(Dir) then
  begin
    if not WizardSilent then
      MsgBox('Bu klasöre yazma izni yok. Kurucuya sağ tıklayıp "Yönetici olarak çalıştır" seçeneğiyle yeniden deneyin.', mbError, MB_OK);
    Exit;
  end;
{checks_code}
  Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
    Result := ValidateTargetDir(WizardDirValue);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if WizardSilent then
  begin
    if not ValidateTargetDir(ExpandConstant('{{app}}')) then
      Result := 'Hedef klasör doğrulaması başarısız.';
  end;
end;

procedure BackupOriginalFile(const AppDir, RelPath: String);
var
  Src, Dst: String;
begin
  Src := AddBackslash(AppDir) + RelPath;
  Dst := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig\\' + RelPath;
  if FileExists(Src) and (not FileExists(Dst)) then
  begin
    ForceDirectories(ExtractFileDir(Dst));
    FileCopy(Src, Dst, False);
  end;
end;

procedure RestoreOriginalFile(const AppDir, RelPath: String);
var
  Src, Dst: String;
begin
  Src := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig\\' + RelPath;
  Dst := AddBackslash(AppDir) + RelPath;
  if FileExists(Src) then
  begin
    ForceDirectories(ExtractFileDir(Dst));
    FileCopy(Src, Dst, False);
  end;
end;

procedure MergeIniKey(const FilePath, TrValue: String);
var
  Raw, Body, Newline, OutText, Line: AnsiString;
  HasBom, Found: Boolean;
  P, LineEnd: Integer;
begin
  if not LoadStringFromFile(FilePath, Raw) then Exit;
  HasBom := (Length(Raw) >= 3) and (Ord(Raw[1]) = 239) and (Ord(Raw[2]) = 187) and (Ord(Raw[3]) = 191);
  if HasBom then
    Body := Copy(Raw, 4, MaxInt)
  else
    Body := Raw;
  if Pos(#13#10, Body) > 0 then
    Newline := #13#10
  else
    Newline := #10;

  OutText := '';
  Found := False;
  P := 1;
  while P <= Length(Body) do
  begin
    LineEnd := P;
    while (LineEnd <= Length(Body)) and (Body[LineEnd] <> #10) do
      Inc(LineEnd);
    Line := Copy(Body, P, LineEnd - P);
    if (Length(Line) > 0) and (Line[Length(Line)] = #13) then
      Line := Copy(Line, 1, Length(Line) - 1);
    if (Length(Line) >= 3) and (Copy(Line, 1, 3) = 'tr=') then
    begin
      if not Found then
      begin
        OutText := OutText + 'tr=' + TrValue;
        Found := True;
      end;
    end
    else
      OutText := OutText + Line;
    if LineEnd <= Length(Body) then
      OutText := OutText + Newline;
    P := LineEnd + 1;
  end;

  if not Found then
  begin
    if (Length(OutText) > 0) and (Copy(OutText, Length(OutText) - Length(Newline) + 1, Length(Newline)) <> Newline) then
      OutText := OutText + Newline;
    OutText := OutText + 'tr=' + TrValue + Newline;
  end;

  if HasBom then
    OutText := Chr(239) + Chr(187) + Chr(191) + OutText;
  SaveStringToFile(FilePath, OutText, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  AppDir: String;
begin
  AppDir := ExpandConstant('{{app}}');
  if CurStep = ssInstall then
  begin
    BackupOriginalFile(AppDir, 'Languages\\language_fonts.ini');
    BackupOriginalFile(AppDir, 'Languages\\internal\\language_fonts.ini');
    BackupOriginalFile(AppDir, 'Languages\\internal\\language_sizes.ini');
  end
  else if CurStep = ssPostInstall then
  begin
    MergeIniKey(AddBackslash(AppDir) + 'Languages\\language_fonts.ini', 'Terminus (TTF)');
    MergeIniKey(AddBackslash(AppDir) + 'Languages\\internal\\language_fonts.ini', 'WenQuanYi Micro Hei');
    MergeIniKey(AddBackslash(AppDir) + 'Languages\\internal\\language_sizes.ini', '12');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDir, BakDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    AppDir := ExpandConstant('{{app}}');
    RestoreOriginalFile(AppDir, 'Languages\\language_fonts.ini');
    RestoreOriginalFile(AppDir, 'Languages\\internal\\language_fonts.ini');
    RestoreOriginalFile(AppDir, 'Languages\\internal\\language_sizes.ini');
    BakDir := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig';
    if DirExists(BakDir) then
      DelTree(BakDir, True, True, True);
  end;
end;
'''


def build_wme_iss(
    stage_dir: Path,
    out_dir: Path,
    output_base_filename: str,
    icon_path: Path,
    payload: list,
    shared_set: set,
    checks: list,
    shared_hashes: dict,
    app_version: str = '1.0.1',
) -> str:
    """Generate clean Inno Setup 6 .iss script for OneShot: World Machine Edition (build 18066744)."""
    files_lines = []
    for rel in payload:
        rel_posix = rel.as_posix()
        src = str((stage_dir / rel).resolve())
        dest_sub = rel.parent.as_posix().replace('/', '\\')
        dest = '{app}' if not dest_sub or dest_sub == '.' else f'{{app}}\\{dest_sub}'
        flags = 'ignoreversion uninsneveruninstall' if rel_posix in shared_set else 'ignoreversion'
        files_lines.append(
            f'Source: "{src}"; DestDir: "{dest}"; Flags: {flags}'
        )
    files_block = '\n'.join(files_lines)

    check_calls = []
    for expected_hash, rel_posix in checks:
        rel_win = rel_posix.replace('/', '\\')
        if rel_posix in shared_hashes:
            patched_hash = shared_hashes[rel_posix]
            check_calls.append(
                f"  if not CheckSharedHash(Dir, '{_pas_escape(rel_win)}', '{expected_hash}', '{patched_hash}') then Exit;"
            )
        else:
            check_calls.append(
                f"  if not CheckSourceHash(Dir, '{_pas_escape(rel_win)}', '{expected_hash}') then Exit;"
            )
    checks_code = '\n'.join(check_calls)

    backup_calls = '\n'.join(
        f"    BackupSharedOriginal(AppDir, '{_pas_escape(rel_p.replace('/', chr(92)))}', '{orig_h}');"
        for rel_p, orig_h in sorted(
            (rel_p, expected_hash) for expected_hash, rel_p in checks if rel_p in shared_set
        )
    )
    restore_calls = '\n'.join(
        f"    RestoreOriginalFile(AppDir, '{_pas_escape(rel_p.replace('/', chr(92)))}');"
        for rel_p in sorted(shared_set)
    )

    return f'''; OneShot: World Machine Edition Türkçe Yama Kurucusu — Inno Setup 6
#define MyAppName "OneShot: World Machine Edition Türkçe Yama"
#define MyAppVersion "{app_version}"
#define MyAppPublisher "OneShot Türkçe Yama"

[Setup]
AppId={{{{5F2E91A4-83C6-4D1B-A742-90E6B3180667}}
AppName={{#MyAppName}}
AppVersion={{#MyAppVersion}}
AppVerName={{#MyAppName}} v{{#MyAppVersion}}
AppPublisher={{#MyAppPublisher}}
DefaultDirName={{code:GetDefaultGameDir}}
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=no
DisableWelcomePage=no
DirExistsWarning=no
AppendDefaultDirName=no
CreateUninstallRegKey=yes
UninstallDisplayName={{#MyAppName}}
UninstallDisplayIcon={{app}}\\OneShotMG.exe
UninstallFilesDir={{app}}\\.oneshot-tr-backup\\uninstaller
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
CloseApplications=yes
CloseApplicationsFilter=OneShotMG.exe
RestartApplications=no
Compression=zip/9
SolidCompression=no
WizardStyle=modern
SetupIconFile={str(icon_path.resolve())}
OutputDir={str(out_dir.resolve())}
OutputBaseFilename={output_base_filename}
VersionInfoVersion={app_version}.0
VersionInfoCompany={{#MyAppPublisher}}
VersionInfoDescription=OneShot: World Machine Edition Türkçe Yama Kurucusu
VersionInfoProductName={{#MyAppName}}
VersionInfoProductVersion={app_version}.0
VersionInfoCopyright=OneShot Türkçe Yama v{app_version}
UsePreviousAppDir=no
AllowNoIcons=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"

[Messages]
turkish.WelcomeLabel1=OneShot WME Türkçe Yama Kurucusu
turkish.WelcomeLabel2=Bu kurucu OneShot: World Machine Edition (Steam sürümü) için Türkçe yamayı kurar.%n%nKurulumdan önce oyun açıksa kapatın. Kurulumdan sonra oyunda Customize > Change Language menüsünden Türkçe dilini seçebilirsiniz.%n%nYamayı istediğiniz zaman Windows Ayarlar > Uygulamalar bölümünden temiz biçimde kaldırabilirsiniz.
turkish.SelectDirDesc=OneShot: World Machine Edition Steam klasörünü seçin.
turkish.SelectDirLabel3=Kurucu Steam kütüphanelerinde OneShot World Machine Edition klasörünü otomatik arar. Farklı bir yerdeyse Gözat düğmesiyle seçebilirsiniz.
turkish.FinishedLabel=OneShot: World Machine Edition Türkçe yama başarıyla kuruldu.%n%nOyunu açıp Customize > Change Language menüsünden Türkçe dilini seçebilirsiniz.

[Files]
{files_block}

[Code]
var
  DetectedGameDir: String;
  DetectionDone: Boolean;

function UnescapeVdfPath(const S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '\\\\', '\\', True);
  StringChangeEx(Result, '/', '\\', True);
end;

function ExtractQuotedValue(const Line, Key: String; var OutVal: String): Boolean;
var
  P, Q1, Q2: Integer;
  Rest: String;
begin
  Result := False;
  OutVal := '';
  P := Pos('"' + Key + '"', LowerCase(Line));
  if P = 0 then Exit;
  Rest := Copy(Line, P + Length(Key) + 2, MaxInt);
  Q1 := Pos('"', Rest);
  if Q1 = 0 then Exit;
  Rest := Copy(Rest, Q1 + 1, MaxInt);
  Q2 := Pos('"', Rest);
  if Q2 = 0 then Exit;
  OutVal := Copy(Rest, 1, Q2 - 1);
  Result := OutVal <> '';
end;

function TryFindInLibrary(const LibPath: String; var GameDir: String): Boolean;
var
  SteamApps, Manifest, InstallDir, Candidate: String;
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := False;
  SteamApps := AddBackslash(LibPath) + 'steamapps';
  Manifest := SteamApps + '\\appmanifest_2915460.acf';
  if not FileExists(Manifest) then Exit;
  if not LoadStringsFromFile(Manifest, Lines) then Exit;
  for I := 0 to GetArrayLength(Lines) - 1 do
  begin
    if ExtractQuotedValue(Lines[I], 'installdir', InstallDir) then
    begin
      if (Pos('\\', InstallDir) = 0) and (Pos('/', InstallDir) = 0) and (Pos('..', InstallDir) = 0) then
      begin
        Candidate := SteamApps + '\\common\\' + InstallDir;
        if FileExists(Candidate + '\\OneShotMG.exe') and DirExists(Candidate + '\\gamedata\\loc') then
        begin
          GameDir := Candidate;
          Result := True;
          Exit;
        end;
      end;
    end;
  end;
end;

function DetectSteamGameDir: String;
var
  Roots: array[0..3] of String;
  RootCount, I, J: Integer;
  Val, VdfPath, LibPath, Found: String;
  Lines: TArrayOfString;
begin
  Result := ExpandConstant('{{commonpf32}}\\Steam\\steamapps\\common\\OneShot World Machine Edition');
  RootCount := 0;
  if RegQueryStringValue(HKCU, 'Software\\Valve\\Steam', 'SteamPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  if RegQueryStringValue(HKLM, 'SOFTWARE\\WOW6432Node\\Valve\\Steam', 'InstallPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  if RegQueryStringValue(HKLM, 'SOFTWARE\\Valve\\Steam', 'InstallPath', Val) and (Val <> '') then
  begin
    Roots[RootCount] := UnescapeVdfPath(Val);
    Inc(RootCount);
  end;
  Roots[RootCount] := ExpandConstant('{{commonpf32}}\\Steam');
  Inc(RootCount);

  for I := 0 to RootCount - 1 do
  begin
    if TryFindInLibrary(Roots[I], Found) then
    begin
      Result := Found;
      Exit;
    end;
    VdfPath := AddBackslash(Roots[I]) + 'steamapps\\libraryfolders.vdf';
    if FileExists(VdfPath) and LoadStringsFromFile(VdfPath, Lines) then
    begin
      for J := 0 to GetArrayLength(Lines) - 1 do
      begin
        if ExtractQuotedValue(Lines[J], 'path', LibPath) then
        begin
          if TryFindInLibrary(UnescapeVdfPath(LibPath), Found) then
          begin
            Result := Found;
            Exit;
          end;
        end;
      end;
    end;
  end;
end;

function GetDefaultGameDir(Param: String): String;
begin
  if not DetectionDone then
  begin
    DetectedGameDir := DetectSteamGameDir;
    DetectionDone := True;
  end;
  Result := DetectedGameDir;
end;

function CheckSourceHash(const Root, RelPath, ExpectedHash: String): Boolean;
var
  FullPath, Actual: String;
begin
  Result := False;
  FullPath := AddBackslash(Root) + RelPath;
  if not FileExists(FullPath) then
  begin
    if not WizardSilent then
      MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor (eksik dosya): ' + RelPath, mbError, MB_OK);
    Exit;
  end;
  Actual := LowerCase(GetSHA256OfFile(FullPath));
  if Actual <> ExpectedHash then
  begin
    if not WizardSilent then
      MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor: ' + RelPath, mbError, MB_OK);
    Exit;
  end;
  Result := True;
end;

function HasBackedUpOriginal(const Root, RelPath, OrigHash: String): Boolean;
var
  InnoBak, ParentDir: String;
  FindRec: TFindRec;
  Cand: String;
begin
  Result := False;
  InnoBak := AddBackslash(Root) + '.oneshot-tr-backup\\inno-orig\\' + RelPath;
  if FileExists(InnoBak) and (LowerCase(GetSHA256OfFile(InnoBak)) = OrigHash) then
  begin
    Result := True;
    Exit;
  end;
  ParentDir := AddBackslash(Root) + '.oneshot-tr-backup';
  if DirExists(ParentDir) and FindFirst(ParentDir + '\\*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0)
           and (FindRec.Name <> '.') and (FindRec.Name <> '..') then
        begin
          Cand := ParentDir + '\\' + FindRec.Name + '\\original\\' + RelPath;
          if FileExists(Cand) and (LowerCase(GetSHA256OfFile(Cand)) = OrigHash) then
          begin
            Result := True;
            Exit;
          end;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
end;

function CheckSharedHash(const Root, RelPath, OrigHash, PatchedHash: String): Boolean;
var
  FullPath, Actual: String;
begin
  Result := False;
  FullPath := AddBackslash(Root) + RelPath;
  if not FileExists(FullPath) then
  begin
    if not WizardSilent then
      MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor (eksik dosya): ' + RelPath, mbError, MB_OK);
    Exit;
  end;
  Actual := LowerCase(GetSHA256OfFile(FullPath));
  if (Actual = OrigHash) or (Actual = PatchedHash) or HasBackedUpOriginal(Root, RelPath, OrigHash) then
  begin
    Result := True;
    Exit;
  end;
  if not WizardSilent then
    MsgBox('Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor: ' + RelPath, mbError, MB_OK);
end;

function CheckFolderWritable(const Dir: String): Boolean;
var
  Probe: String;
begin
  Result := False;
  Probe := AddBackslash(Dir) + '.oneshot-tr-write-check.tmp';
  if SaveStringToFile(Probe, 'ok', False) then
  begin
    DeleteFile(Probe);
    Result := True;
  end;
end;

function ValidateTargetDir(const Dir: String): Boolean;
begin
  Result := False;
  if FileExists(AddBackslash(Dir) + 'oneshot.exe') and not FileExists(AddBackslash(Dir) + 'OneShotMG.exe') then
  begin
    if not WizardSilent then
      MsgBox('Seçilen klasör normal OneShot sürümüne ait. Lütfen World Machine Edition klasörünü seçin veya normal OneShot kurucusunu kullanın.', mbError, MB_OK);
    Exit;
  end;
  if (not FileExists(AddBackslash(Dir) + 'OneShotMG.exe')) or (not DirExists(AddBackslash(Dir) + 'gamedata\\loc')) then
  begin
    if not WizardSilent then
      MsgBox('OneShot: World Machine Edition Steam klasörünü seçin (OneShotMG.exe ve gamedata\\loc bulunamadı).', mbError, MB_OK);
    Exit;
  end;
  if not CheckFolderWritable(Dir) then
  begin
    if not WizardSilent then
      MsgBox('Bu klasöre yazma izni yok. Kurucuya sağ tıklayıp "Yönetici olarak çalıştır" seçeneğiyle yeniden deneyin.', mbError, MB_OK);
    Exit;
  end;
{checks_code}
  Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
    Result := ValidateTargetDir(WizardDirValue);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if WizardSilent then
  begin
    if not ValidateTargetDir(ExpandConstant('{{app}}')) then
      Result := 'Hedef klasör doğrulaması başarısız.';
  end;
end;

procedure BackupSharedOriginal(const AppDir, RelPath, OrigHash: String);
var
  Src, Dst: String;
begin
  Src := AddBackslash(AppDir) + RelPath;
  Dst := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig\\' + RelPath;
  if FileExists(Src) and (not FileExists(Dst)) and (LowerCase(GetSHA256OfFile(Src)) = OrigHash) then
  begin
    ForceDirectories(ExtractFileDir(Dst));
    FileCopy(Src, Dst, False);
  end;
end;

procedure RestoreOriginalFile(const AppDir, RelPath: String);
var
  Src, Dst: String;
begin
  Src := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig\\' + RelPath;
  Dst := AddBackslash(AppDir) + RelPath;
  if FileExists(Src) then
  begin
    ForceDirectories(ExtractFileDir(Dst));
    FileCopy(Src, Dst, False);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  AppDir: String;
begin
  if CurStep = ssInstall then
  begin
    AppDir := ExpandConstant('{{app}}');
{backup_calls}
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDir, BakDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    AppDir := ExpandConstant('{{app}}');
{restore_calls}
    BakDir := AddBackslash(AppDir) + '.oneshot-tr-backup\\inno-orig';
    if DirExists(BakDir) then
      DelTree(BakDir, True, True, True);
  end;
end;
'''


def run_inno_silent_install(exe: Path, target_dir: Path) -> None:
    res = subprocess.run(
        [str(exe), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={str(target_dir)}'],
        capture_output=True, text=True
    )
    if res.returncode != 0:
        raise RuntimeError(f'Inno Setup silent install failed (rc={res.returncode}): {res.stdout} {res.stderr}')


def run_inno_silent_uninstall(target_dir: Path) -> None:
    unins = target_dir / '.oneshot-tr-backup/uninstaller/unins000.exe'
    assert unins.exists(), f'Uninstaller missing: {unins}'
    res = subprocess.run(
        [str(unins), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'],
        capture_output=True, text=True
    )
    if res.returncode != 0:
        raise RuntimeError(f'Inno Setup silent uninstall failed (rc={res.returncode})')
    # Inno Setup uninstaller spawns a helper in %TEMP% to delete itself; wait briefly until finished
    for _ in range(50):
        if not unins.exists():
            break
        time.sleep(0.15)
