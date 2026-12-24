;//Instalador Inno Setup de Nirvana: onedir de PyInstaller + icono propio//

#ifndef AppVersion
;//T10 inyecta /DAppVersion desde pyproject.toml al compilar en CI//
#define AppVersion "0.1.0"
#endif

[Setup]
AppId={{7B1F0A3C-52D6-4E8B-9C4A-1F2D3E4B5A6C}
AppName=Nirvana
AppVersion={#AppVersion}
AppPublisher=Nirvana contributors
AppPublisherURL=https://example.invalid/nirvana
DefaultDirName={autopf}\Nirvana
DefaultGroupName=Nirvana
UninstallDisplayName=Nirvana
UninstallDisplayIcon={app}\Nirvana.exe
SetupIconFile=..\icons\generated\nirvana.ico
OutputDir=..\..\dist\windows
OutputBaseFilename=Nirvana-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
;//Escritorio opcional y desmarcado: el acceso del menu Inicio siempre se crea//
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked

[Components]
;//Un solo componente: la aplicacion. Los modelos Vosk/NeMo van por manifiesto (T7)//
Name: "app"; Description: "Nirvana (aplicación)"; Types: full compact custom; Flags: fixed

[Files]
Source: "..\..\dist\windows\Nirvana\*"; DestDir: "{app}"; Components: app; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Nirvana"; Filename: "{app}\Nirvana.exe"; Components: app
Name: "{autodesktop}\Nirvana"; Filename: "{app}\Nirvana.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Nirvana.exe"; Description: "Iniciar Nirvana ahora"; Flags: nowait postinstall skipifsilent

;//[UninstallDelete] no se declara a proposito: el desinstalador debe eliminar
;//solo lo instalado por [Files]/[Icons]. Los datos de usuario (%APPDATA%\nirvana,
;//configuracion y modelos descargados) se preservan tras desinstalar.
