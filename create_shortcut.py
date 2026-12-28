"""Run once on Windows: puts a "Campus Assistant" icon on the desktop."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
pythonw = Path(sys.executable).with_name("pythonw.exe")     # Python without a command window


def quoted(value):
    return "'" + str(value).replace("'", "''") + "'"


script = f"""
$desktop = [Environment]::GetFolderPath('Desktop')
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$desktop\\Campus Assistant.lnk")
$link.TargetPath = {quoted(pythonw)}
$link.Arguments = {quoted(f'"{HERE / "launcher.pyw"}"')}
$link.WorkingDirectory = {quoted(HERE)}
$link.IconLocation = {quoted(HERE / "icon.ico")}
$link.Save()
"""
subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
print("Done. Look for Campus Assistant on your desktop.")
