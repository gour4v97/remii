"""Cross-platform login autostart: Windows HKCU Run, macOS LaunchAgent, Linux systemd user."""
import os
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _value_for(script: str) -> str:
    if getattr(sys, "frozen", False):  # installed build: the running .exe is the app
        return f'"{Path(sys.executable).resolve()}"'
    exe = Path(sys.executable)
    if sys.platform == "win32":
        name = "pythonw.exe" if exe.name == "python.exe" else exe.name
        exe = exe.with_name(name)  # pythonw → no console flash at login
    return f'"{exe}" "{Path(script).resolve()}"'


def _mac_plist(app: str) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"com.gour4v97.{app}.plist"


def _linux_unit(app: str) -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd" / "user" / f"{app}.service"


def set_autostart(app: str, script: str, on: bool) -> None:
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, app, 0, winreg.REG_SZ, _value_for(script))
            else:
                try:
                    winreg.DeleteValue(k, app)
                except FileNotFoundError:
                    pass
        return

    if sys.platform == "darwin":
        plist = _mac_plist(app)
        if on:
            plist.parent.mkdir(parents=True, exist_ok=True)
            cmd = _value_for(script).replace('"', "")
            parts = cmd.split()
            args_xml = "\n".join(f"      <string>{p}</string>" for p in parts)
            plist.write_text(
                f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                f'<plist version="1.0"><dict>\n'
                f'  <key>Label</key><string>com.gour4v97.{app}</string>\n'
                f'  <key>ProgramArguments</key><array>\n{args_xml}\n  </array>\n'
                f'  <key>RunAtLoad</key><true/>\n'
                f'</dict></plist>\n',
                encoding="utf-8",
            )
        else:
            plist.unlink(missing_ok=True)
        return

    unit = _linux_unit(app)
    if on:
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(
            f"[Unit]\nDescription=Remi Suite ({app})\n\n"
            f"[Service]\nExecStart={_value_for(script)}\nRestart=on-failure\n\n"
            f"[Install]\nWantedBy=default.target\n",
            encoding="utf-8",
        )
        subprocess.run(["systemctl", "--user", "enable", unit.name], check=False)
    else:
        subprocess.run(["systemctl", "--user", "disable", unit.name], check=False)
        unit.unlink(missing_ok=True)


def autostart_status(app: str) -> str:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as k:
                val, _ = winreg.QueryValueEx(k, app)
                return val
        except FileNotFoundError:
            return ""
    if sys.platform == "darwin":
        p = _mac_plist(app)
        return str(p) if p.exists() else ""
    u = _linux_unit(app)
    return str(u) if u.exists() else ""


def handle_cli(app: str, script: str, value: str | None) -> int:
    """`autostart on|off|status` CLI; returns process exit code."""
    if value == "on":
        set_autostart(app, script, True)
        print(f"autostart enabled for {app}")
        return 0
    if value == "off":
        set_autostart(app, script, False)
        print(f"autostart disabled for {app}")
        return 0
    cur = autostart_status(app)
    print(f"autostart: {'on — ' + cur if cur else 'off'}")
    return 0
