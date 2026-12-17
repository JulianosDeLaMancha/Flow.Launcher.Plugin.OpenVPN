"""Flow Launcher plugin: list OpenVPN profiles (.ovpn) and connect to one.

Usage in Flow Launcher:  vpn              -> all profiles, then the commands below
                         vpn work         -> profiles whose name contains "work"
Enter on a profile starts the connection.

Commands (typed after the keyword, matched by prefix: "vpn rec" -> reconnect):
    vpn disconnect     disconnect the VPN
    vpn reconnect      reconnect the last profile used
    vpn pause [min]    disconnect, then reconnect automatically after [min] minutes (default 5)
    vpn config         open the configuration file

Only the Python standard library is used (nothing to pip install).

Optional configuration file (JSON):
    %APPDATA%\\OpenVPN-FlowLauncher\\config.json
    {
      "profile_folders": ["D:\\\\vpn", "C:\\\\Users\\\\me\\\\OpenVPN\\\\config"],
      "mode": "auto",               // "auto" | "gui" | "console"
      "openvpn_exe": "C:\\\\Program Files\\\\OpenVPN\\\\bin\\\\openvpn.exe",
      "openvpn_gui_exe": "C:\\\\Program Files\\\\OpenVPN\\\\bin\\\\openvpn-gui.exe"
    }
"""

import json
import os
import re
import subprocess
import sys
import time

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join("assets", "icon.png")
UNSAFE_PATH = re.compile(r'["`\r\n]')


def config_path():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "OpenVPN-FlowLauncher", "config.json")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def program_files_dirs():
    dirs = []
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        value = os.environ.get(var)
        if value and value not in dirs:
            dirs.append(value)
    return dirs


def gui_config_folders():
    """Folders OpenVPN GUI reads profiles from."""
    folders = [os.path.join(os.path.expanduser("~"), "OpenVPN", "config")]
    folders += [os.path.join(pf, "OpenVPN", "config") for pf in program_files_dirs()]
    return folders


def profile_folders(config):
    configured = config.get("profile_folders")
    if isinstance(configured, list) and configured:
        folders = [os.path.expandvars(os.path.expanduser(str(p))) for p in configured]
    else:
        folders = gui_config_folders()
    return [f for f in folders if os.path.isdir(f)]


def find_profiles(config):
    seen, profiles = set(), []
    for folder in profile_folders(config):
        for root, _dirs, files in os.walk(folder):
            for name in files:
                full = os.path.normpath(os.path.join(root, name))
                if name.lower().endswith(".ovpn") and full.lower() not in seen:
                    seen.add(full.lower())
                    profiles.append(full)
    return sorted(profiles, key=lambda p: os.path.basename(p).lower())


def find_exe(config, key, filename):
    configured = config.get(key)
    if configured and os.path.isfile(configured):
        return configured
    for pf in program_files_dirs():
        candidate = os.path.join(pf, "OpenVPN", "bin", filename)
        if os.path.isfile(candidate):
            return candidate
    return None


def profile_name(path):
    return os.path.basename(path)[: -len(".ovpn")]


def in_gui_config_dir(path):
    """OpenVPN GUI connects by profile name, only for profiles in its own config folders."""
    full = os.path.normcase(os.path.abspath(path))
    for folder in gui_config_folders():
        base = os.path.normcase(os.path.abspath(folder)) + os.sep
        if full.startswith(base):
            return True
    return False


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
DEFAULT_PAUSE_MINUTES = 5
MAX_PAUSE_MINUTES = 24 * 60

COMMANDS = {
    "disconnect": ("Déconnecter le VPN / Disconnect VPN", "Coupe la connexion OpenVPN active"),
    "reconnect": ("Reconnecter / Reconnect", "Relance le dernier profil utilisé"),
    "pause": ("Pause / Pause", "Coupe le VPN puis le relance après N minutes (vpn pause 10)"),
    "config": ("Configuration / Settings", None),
}


def state_path():
    return os.path.join(os.path.dirname(config_path()), "state.json")


def load_state():
    try:
        with open(state_path(), encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(**values):
    state = load_state()
    state.update(values)
    try:
        os.makedirs(os.path.dirname(state_path()), exist_ok=True)
        with open(state_path(), "w", encoding="utf-8") as f:
            json.dump(state, f)
    except OSError:
        pass


def command_result(name, argument=""):
    title, subtitle = COMMANDS[name]
    if name == "config":
        subtitle = config_path()
    if name == "pause":
        minutes = parse_minutes(argument)
        title = "Pause {} min / Pause {} min".format(minutes, minutes)
    return {
        "Title": title,
        "SubTitle": subtitle,
        "IcoPath": ICON,
        "JsonRPCAction": {"method": "command", "parameters": [name, argument]},
    }


def parse_minutes(argument):
    try:
        minutes = int(str(argument).strip())
    except ValueError:
        return DEFAULT_PAUSE_MINUTES
    return min(max(minutes, 1), MAX_PAUSE_MINUTES)


def query(search):
    config = load_config()
    needle = (search or "").strip().lower()
    parts = needle.split(None, 1)
    word = parts[0] if parts else ""
    argument = parts[1] if len(parts) > 1 else ""

    commands = []
    if word:
        # "vpn pause 10": only the matching command is shown, with its argument.
        commands = [command_result(n, argument) for n in COMMANDS if n.startswith(word)]
        if len(parts) > 1 and word in COMMANDS:
            return [command_result(word, argument)]
    else:
        commands = [command_result(n) for n in COMMANDS]

    profiles = []
    for path in find_profiles(config):
        name = profile_name(path)
        if needle and needle not in name.lower():
            continue
        profiles.append(
            {
                "Title": name,
                "SubTitle": path,
                "IcoPath": ICON,
                "JsonRPCAction": {"method": "connect", "parameters": [path]},
            }
        )

    # Typing a command prefix shows the commands first; an empty query shows the profiles first.
    results = commands + profiles if word else profiles + commands
    if not profiles and not commands:
        folders = ", ".join(map(str, config["profile_folders"])) if config.get("profile_folders") else ", ".join(
            gui_config_folders()
        )
        results.append(
            {
                "Title": "Aucun profil .ovpn trouvé / No .ovpn profile found",
                "SubTitle": "Dossiers: " + folders,
                "IcoPath": ICON,
            }
        )
    return results


def powershell_quote(value):
    return "'" + value.replace("'", "''") + "'"


def run_elevated(exe, args, workdir=None):
    """Run a program as administrator (UAC prompt) without keeping a console of our own."""
    arg_list = ",".join(powershell_quote(a) for a in args)
    script = "Start-Process -FilePath {} -ArgumentList {}".format(powershell_quote(exe), arg_list)
    if workdir:
        script += " -WorkingDirectory " + powershell_quote(workdir)
    script += " -Verb RunAs"
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script], creationflags=NO_WINDOW)


def connect(path):
    # Refuse anything that is not an existing .ovpn file, or that could break the command line.
    if not path.lower().endswith(".ovpn") or UNSAFE_PATH.search(path) or not os.path.isfile(path):
        return

    config = load_config()
    mode = config.get("mode", "auto")
    gui = find_exe(config, "openvpn_gui_exe", "openvpn-gui.exe")
    exe = find_exe(config, "openvpn_exe", "openvpn.exe")

    if mode in ("auto", "gui") and gui and in_gui_config_dir(path):
        subprocess.Popen([gui, "--command", "connect", profile_name(path)], cwd=os.path.dirname(path))
        save_state(last_profile=path, method="gui")
        return

    if mode == "gui":
        return

    # Console mode: run openvpn.exe elevated (it needs administrator rights) in its own window,
    # so that username/password prompts are visible.
    run_elevated(exe or "openvpn.exe", ["--config", '"' + path + '"'], os.path.dirname(path))
    save_state(last_profile=path, method="console")


def disconnect():
    config = load_config()
    state = load_state()
    gui = find_exe(config, "openvpn_gui_exe", "openvpn-gui.exe")
    if state.get("method") == "gui" and gui:
        subprocess.Popen([gui, "--command", "disconnect_all"])
    else:
        run_elevated("taskkill", ["/IM", "openvpn.exe", "/F"])


def reconnect():
    last = load_state().get("last_profile")
    if not last or not os.path.isfile(last):
        return
    disconnect()
    time.sleep(2)  # let the previous tunnel go down before starting the new one
    connect(last)


def pause(minutes):
    """Disconnect now and reconnect the same profile after `minutes`, from a detached helper process."""
    minutes = parse_minutes(minutes)
    last = load_state().get("last_profile")
    if not last:
        return
    disconnect()
    helper = "import sys,time,json,subprocess;time.sleep(int(sys.argv[2])*60);" \
             "subprocess.run([sys.executable,sys.argv[1],json.dumps({'method':'reconnect_after_pause'})])"
    subprocess.Popen(
        [sys.executable, "-c", helper, os.path.abspath(__file__), str(minutes)],
        creationflags=DETACHED | NO_WINDOW,
        close_fds=True,
    )


def open_config():
    path = config_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"profile_folders": gui_config_folders()[:1], "mode": "auto"}, f, indent=2)
    if hasattr(os, "startfile"):
        os.startfile(path)  # noqa: opens in the default editor (Windows)


def run_command(name, argument=""):
    if name == "disconnect":
        disconnect()
    elif name == "reconnect":
        reconnect()
    elif name == "pause":
        pause(argument)
    elif name == "config":
        open_config()


def main():
    request = json.loads(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else {}
    method = request.get("method", "query")
    params = request.get("parameters") or [""]

    if method == "query":
        print(json.dumps({"result": query(params[0])}))
    elif method == "connect":
        connect(params[0])
        print(json.dumps({}))
    elif method == "command":
        run_command(params[0], params[1] if len(params) > 1 else "")
        print(json.dumps({}))
    elif method == "reconnect_after_pause":
        last = load_state().get("last_profile")
        if last:
            connect(last)
    else:
        print(json.dumps({"result": []}))


if __name__ == "__main__":
    main()
