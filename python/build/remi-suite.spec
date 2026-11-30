# PyInstaller spec: builds voice_trans.exe + remi.exe into ONE shared folder
# (dist/RemiSuite/), so the Python runtime and libraries are not duplicated.
# Run from the python/ folder:  py -m PyInstaller --noconfirm --clean build/remi-suite.spec
from PyInstaller.utils.hooks import collect_submodules

ROOT = SPECPATH + "/.."          # python/
ICON = SPECPATH + "/remi.ico"

hidden = collect_submodules("pyttsx3") + ["comtypes", "win32com", "pystray._win32"]
datas = [(ROOT + "/ui", "ui")]   # the built Svelte UI, served by voicecore/ui_server.py

def analysis(script):
    return Analysis(
        [ROOT + "/" + script],
        pathex=[ROOT],
        datas=datas,
        hiddenimports=hidden,
        excludes=["tkinter", "pytest"],
    )

a_vt = analysis("voice_trans.py")
a_remi = analysis("remi.py")
MERGE((a_vt, "voice_trans", "voice_trans"), (a_remi, "remi", "remi"))

def make_exe(a, name):
    return EXE(
        PYZ(a.pure),
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        icon=ICON,
        console=False,   # tray apps: no console window
    )

exe_vt = make_exe(a_vt, "voice_trans")
exe_remi = make_exe(a_remi, "remi")

COLLECT(
    exe_vt, a_vt.binaries, a_vt.datas,
    exe_remi, a_remi.binaries, a_remi.datas,
    name="RemiSuite",
)
