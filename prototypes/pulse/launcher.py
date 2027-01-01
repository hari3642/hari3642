"""Per-user Pulse launcher for Windows. No elevation or stored unlock tokens."""
import ctypes
from ctypes import wintypes
import getpass
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
WINDOWLESS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def private_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "PulsePrivate"


def derive(phrase, salt):
    return hashlib.pbkdf2_hmac("sha256", phrase.encode("utf-8"), salt, 600000)


def new_key():
    while True:
        phrase = getpass.getpass("Set a private Pulse passphrase (12+ characters): ")
        if 12 <= len(phrase.strip()) and len(phrase) <= 256:
            if phrase == getpass.getpass("Repeat passphrase: "):
                salt = secrets.token_bytes(16)
                return salt + derive(phrase, salt)
        print("Use 12 to 256 characters and enter the same passphrase twice.")


def read_key():
    try:
        key = (private_dir() / "dashboard.v1").read_bytes()
    except FileNotFoundError:
        return None
    if len(key) != 48:
        raise ValueError("Damaged Pulse login file")
    return key


def save_key(key):
    folder = private_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as output:
        output.write(key)
    try:
        os.replace(output.name, folder / "dashboard.v1")
    finally:
        Path(output.name).unlink(missing_ok=True)


def matches(key, value):
    return (isinstance(value, str) and 0 < len(value) <= 256 and
            secrets.compare_digest(derive(value, key[:16]), key[16:]))


class Instance:
    """An auto-reset event lets another shortcut reopen this session's server."""
    def __init__(self):
        k = self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateEventW.restype = wintypes.HANDLE
        k.SetEvent.argtypes = k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        label = hashlib.sha256(str(private_dir()).casefold().encode()).hexdigest()[:24]
        ctypes.set_last_error(0)
        self.handle = k.CreateEventW(None, False, False, "Local\\PulseDashboard-" + label)
        err = ctypes.get_last_error()
        if not self.handle:
            raise ctypes.WinError(err)
        self.owner = err != 183  # ERROR_ALREADY_EXISTS

    def reopen(self):
        if not self.kernel.SetEvent(self.handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def requested(self):
        return self.kernel.WaitForSingleObject(self.handle, 0) == 0

    def close(self):
        self.kernel.CloseHandle(self.handle)


# Launch Python directly from Windows shortcuts. No command shell or secret
# appears in the link. Only touch a previously marked Pulse shortcut.
LINK_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$marker = 'Pulse Local AI | Private dashboard'
$desktop = Join-Path $env:PULSE_DESKTOP 'Open Pulse.lnk'
$startup = Join-Path $env:PULSE_STARTUP 'Pulse Local AI.lnk'
$links = if ($env:PULSE_ACTION -eq 'disable') { @($startup) } else { @($desktop, $startup) }
foreach ($path in $links) {
    if ((Test-Path -LiteralPath $path) -and ($shell.CreateShortcut($path).Description -ne $marker)) {
        throw "Unrelated shortcut already exists at $path"
    }
}
if ($env:PULSE_ACTION -eq 'disable') {
    if (Test-Path -LiteralPath $startup) { Remove-Item -LiteralPath $startup }
    exit 0
}
foreach ($path in $links) {
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $env:PULSE_PYTHON
    $link.Arguments = '-E -s "' + $env:PULSE_SCRIPT + '" background'
    $link.WorkingDirectory = $env:PULSE_HOME
    $link.Description = $marker
    $link.Save()
    $saved = $shell.CreateShortcut($path)
    if ($saved.TargetPath -ne $env:PULSE_PYTHON -or $saved.Arguments -ne $link.Arguments) {
        throw "Unable to verify $path"
    }
}
"""


def special_folder(number):
    path = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, number, None, 0, path) != 0 or not path.value:
        raise OSError("Windows could not locate the shortcut folder")
    return Path(path.value)


def windowed_python():
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.is_file():
        raise FileNotFoundError("Python 3.12 for Windows must include pythonw.exe")
    return exe


def shortcuts(action, *, startup=None, desktop=None):
    if action not in ("enable", "disable"):
        raise ValueError("Unknown shortcut action")
    startup = startup or special_folder(7)  # CSIDL_STARTUP
    desktop = desktop or special_folder(16)  # CSIDL_DESKTOPDIRECTORY
    env = dict(os.environ, PULSE_DESKTOP=str(desktop), PULSE_STARTUP=str(startup),
               PULSE_HOME=str(ROOT), PULSE_SCRIPT=str(ROOT / "launcher.py"),
               PULSE_PYTHON=str(windowed_python()) if action == "enable" else "",
               PULSE_ACTION=action)
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", LINK_SCRIPT],
                   check=True, env=env, timeout=30, creationflags=WINDOWLESS)


def open_dashboard(background):
    instance = Instance()
    try:
        if not instance.owner:
            instance.reopen()
            return
        key = read_key()
        if key is None:
            if background:
                raise RuntimeError("Automatic startup requires a saved passphrase.")
            print("This passphrase lasts for this run. Use EnableAutoStart.cmd for automatic startup.")
            key = new_key()
        from monitor import serve
        serve(instance, key)
    finally:
        instance.close()


def main(action):
    if action == "enable":
        print("Pulse will start at Windows sign-in and open a locked dashboard.")
        print("The desktop shortcut reopens it. GitHub keeps the existing sync preference.")
        if read_key() is None:
            running = Instance()
            try:
                if not running.owner:
                    print("Stop the temporary Pulse server first, then run EnableAutoStart.cmd again.")
                    sys.exit(1)
                save_key(new_key())
            finally:
                running.close()
        else:
            print("Using the saved Pulse passphrase.")
        shortcuts("enable")
        subprocess.Popen([str(windowed_python()), "-E", "-s", str(ROOT / "launcher.py"), "background"],
                         cwd=ROOT, creationflags=WINDOWLESS, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("Enabled. Use Open Pulse on the desktop. DisableAutoStart.cmd turns off sign-in startup.")
    elif action == "disable":
        shortcuts("disable")
        print("Automatic startup disabled. The desktop shortcut and saved settings remain available.")
    elif action == "password":
        key = read_key()
        if key is None or not matches(key, getpass.getpass("Current Pulse passphrase: ")):
            raise ValueError("Check your current password or enable startup first.")
        save_key(new_key())
        print("Passphrase changed. Restart Pulse to use it.")
    elif action in ("open", "background"):
        open_dashboard(action == "background")
    else:
        raise ValueError("Use enable, disable, password, open or background.")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "open"
    try:
        main(action)
    except KeyboardInterrupt:
        pass
    except Exception:
        if action != "background":
            raise
        ctypes.windll.user32.MessageBoxW(
            None, "Pulse could not start. Open Start.cmd in the Pulse folder to diagnose. "
                  "If setup is incomplete, run EnableAutoStart.cmd.", "Pulse Local AI", 16)
        sys.exit(1)
