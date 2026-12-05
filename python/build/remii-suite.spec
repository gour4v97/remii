# PyInstaller spec: builds remii.exe (tray, console=False) + remii-cli.exe (console=True)
# into ONE shared folder (dist/RemiiSuite/), so Python runtime and libraries are not duplicated.
# Run from the python/ folder:  py -m PyInstaller --noconfirm --clean build/remii-suite.spec
from PyInstaller.utils.hooks import collect_submodules

ROOT = SPECPATH + "/.."          # python/
ICON = SPECPATH + "/remii.ico"

hidden = collect_submodules("pyttsx3") + ["comtypes", "win32com", "pystray._win32"]
datas = [(ROOT + "/ui", "ui")]   # the built Svelte UI, served by voicecore/ui_server.py

a_remii = Analysis(
    [ROOT + "/remii.py"],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest"],
)

pyz = PYZ(a_remii.pure)

exe_remii = EXE(
    pyz,
    a_remii.scripts,
    [],
    exclude_binaries=True,
    name="remii",
    icon=ICON,
    console=False,   # tray app: no console window
)

exe_cli = EXE(
    pyz,
    a_remii.scripts,
    [],
    exclude_binaries=True,
    name="remii-cli",
    icon=ICON,
    console=True,    # console entrypoint for `remii-cli doctor`, `remii-cli say`, etc.
)

COLLECT(
    exe_remii,
    exe_cli,
    a_remii.binaries,
    a_remii.datas,
    name="RemiiSuite",
)
