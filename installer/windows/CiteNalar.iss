; Installer Windows x64 CiteNalar (Inno Setup 6). Dibangun oleh .github/workflows/package-windows.yml.
; Per-pengguna (tanpa hak admin) ke %LOCALAPPDATA%\Programs\CiteNalar. Data pengguna (proyek, app.db,
; engine.db, model, kunci API di Credential Locker) TIDAK ada di folder instalasi dan tidak dihapus saat uninstall.
; Belum ditandatangani (D3): Windows SmartScreen akan memperingatkan saat dijalankan.
;
; Parameter (/D...): AppVersion, SourceApp (hasil dotnet publish), SourceEngine (dist\engine),
;                    SourceMl (dist\engine-ml, opsional), OutputDir, OutputName.
; Tanpa SourceMl: installer kecil; komponen AI diunduh dari aplikasi (menu Model AI) ke folder data pengguna.
; Dengan SourceMl: installer offline (CiteNalar-win-x64-offline.exe) yang membawa komponen AI.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifndef OutputDir
  #define OutputDir "out"
#endif
#ifndef OutputName
  #define OutputName "CiteNalar-win-x64"
#endif

[Setup]
AppId={{D91C3CE5-6A56-49E7-B66D-162631875A3E}
AppName=CiteNalar
AppVersion={#AppVersion}
AppVerName=CiteNalar {#AppVersion}
AppPublisher=CiteNalar
AppPublisherURL=https://github.com/saminarizal/citenalar
DefaultDirName={localappdata}\Programs\CiteNalar
DefaultGroupName=CiteNalar
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
; Ukuran unduhan: kompresi padat (solid) dengan kamus 64 MB. Puluhan ribu berkas Python kecil yang mirip
; terkompresi jauh lebih baik dalam satu blok; "solidbreak" memisahkan blok per komponen sehingga instalasi
; Ringkas tidak perlu membuka blok komponen AI.
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\CiteNalar.Desktop.exe
UninstallDisplayName=CiteNalar
CloseApplications=yes
SetupLogging=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

#ifdef SourceMl
[Types]
Name: "full"; Description: "Lengkap (dengan komponen AI lokal)"
Name: "compact"; Description: "Ringkas (verifikasi metadata saja)"
Name: "custom"; Description: "Pilih sendiri"; Flags: iscustom

[Components]
Name: "main"; Description: "CiteNalar (aplikasi + AI Engine inti)"; Types: full compact custom; Flags: fixed
Name: "ml"; Description: "Komponen AI lokal: PyTorch + Transformers untuk NLI/embedding (model diunduh terpisah di menu Model AI)"; Types: full
#else
[Types]
Name: "full"; Description: "Standar (komponen AI lokal dapat diunduh nanti dari menu Model AI)"

[Components]
Name: "main"; Description: "CiteNalar (aplikasi + AI Engine inti)"; Types: full; Flags: fixed
#endif

[Tasks]
Name: "desktopicon"; Description: "Buat ikon di Desktop"; Flags: unchecked

[Files]
Source: "{#SourceApp}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: main
Source: "{#SourceEngine}\*"; DestDir: "{app}\engine"; Flags: ignoreversion recursesubdirs createallsubdirs solidbreak; Components: main
#ifdef SourceMl
Source: "{#SourceMl}\*"; DestDir: "{app}\engine-ml"; Flags: ignoreversion recursesubdirs createallsubdirs solidbreak; Components: ml
#endif

[InstallDelete]
; Pemasangan ulang tanpa komponen ML: buang pack lama agar engine tidak memuat versi yang tidak cocok
Type: filesandordirs; Name: "{app}\engine"
Type: filesandordirs; Name: "{app}\engine-ml"

[UninstallDelete]
; __pycache__ yang dibuat saat engine berjalan
Type: filesandordirs; Name: "{app}\engine"
Type: filesandordirs; Name: "{app}\engine-ml"

[Icons]
Name: "{autoprograms}\CiteNalar"; Filename: "{app}\CiteNalar.Desktop.exe"
Name: "{autodesktop}\CiteNalar"; Filename: "{app}\CiteNalar.Desktop.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CiteNalar.Desktop.exe"; Description: "Jalankan CiteNalar"; Flags: nowait postinstall skipifsilent

[Code]
function WebView2Installed(): Boolean;
var
  V: String;
begin
  Result :=
    RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', V) and (V <> '') and (V <> '0.0.0.0')
    or RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if (not WizardSilent()) and (not WebView2Installed()) then
    MsgBox('Microsoft Edge WebView2 Runtime tidak terdeteksi. CiteNalar membutuhkannya untuk menampilkan antarmuka.' + #13#10 +
           'Windows 11 biasanya sudah memilikinya. Bila aplikasi tidak tampil, pasang "WebView2 Runtime" dari situs Microsoft.',
           mbInformation, MB_OK);
end;
