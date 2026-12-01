# PyInstaller spec: builds remi.exe (tray, console=False) + remi-cli.exe (console=True)
# into ONE shared folder (dist/RemiSuite/), so Python runtime and libraries are not duplicated.
# Run from the python/ folder:  py -m PyInstaller --noconfirm --clean build/remi-suite.spec
from PyInstaller.utils.hooks import collect_submodules

ROOT = SPECPATH + "/.."          # python/
ICON = SPECPATH + "/remi.ico"

hidden = collect_submodules("pyttsx3") + ["comtypes", "win32com", "pystray._win32"]
datas = [(ROOT + "/ui", "ui")]   # the built Svelte UI, served by voicecore/ui_server.py

a_remi = Analysis(
    [ROOT + "/remi.py"],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest"],
)

pyz = PYZ(a_remi.pure)

exe_remi = EXE(
    pyz,
    a_remi.scripts,
    [],
    exclude_binaries=True,
    name="remi",
    icon=ICON,
    console=False,   # tray app: no console window
)

exe_cli = EXE(
    pyz,
    a_remi.scripts,
    [],
    exclude_binaries=True,
    name="remi-cli",
    icon=ICON,
    console=True,    # console entrypoint for `remi-cli doctor`, `remi-cli say`, etc.
)

COLLECT(
    exe_remi,
    exe_cli,
    a_remi.binaries,
    a_remi.datas,
    name="RemiSuite",
)
