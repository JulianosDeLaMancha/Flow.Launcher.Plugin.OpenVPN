# OpenVPN — Flow Launcher plugin

A [Flow Launcher](https://www.flowlauncher.com/) plugin for Windows that controls OpenVPN from the keyboard: connect, disconnect, reconnect, or pause the VPN. It uses the OpenVPN profiles (`.ovpn`) already saved on your computer.

The plugin only uses the Python standard library: there is nothing to install with `pip`.

> **Note:** this plugin was generated with the help of AI. Review the code before using it, and report any issue you find.

## Requirements

- Windows
- [Flow Launcher](https://www.flowlauncher.com/) with Python set up (Settings → General → Python)
- [OpenVPN](https://openvpn.net/community-downloads/) installed (OpenVPN GUI and/or `openvpn.exe`)

## Installation

1. Copy the plugin folder into Flow Launcher's plugins folder:
   `%APPDATA%\FlowLauncher\Plugins\OpenVPN`
2. Restart Flow Launcher (or run `Reload Plugin Data`).

The folder must contain `plugin.json`, `main.py` and `assets/icon.png`.

## Usage

The plugin keyword is `vpn`.

| Input | Effect |
| --- | --- |
| `vpn` | Lists all profiles, then the commands |
| `vpn work` | Lists the profiles whose name contains "work" |
| `vpn disconnect` | Stops the active OpenVPN connection |
| `vpn reconnect` | Restarts the last profile used |
| `vpn pause` | Disconnects the VPN and reconnects it automatically after 5 minutes |
| `vpn pause 15` | Same, after 15 minutes (from 1 minute to 24 hours) |
| `vpn config` | Opens the configuration file (and creates it if it does not exist) |

Press Enter on a profile to connect.

Commands are matched by prefix: `vpn rec` shows "Reconnect", `vpn dis` shows "Disconnect". When the input starts like a command, commands are shown before profiles.

## Where profiles are searched

By default, the plugin looks for `.ovpn` files (including subfolders) in the OpenVPN GUI folders:

- `%USERPROFILE%\OpenVPN\config`
- `C:\Program Files\OpenVPN\config` (and the `Program Files (x86)` equivalent)

To use other folders, set `profile_folders` in the configuration (see below). These folders then replace the default ones.

## How the connection is started

The plugin picks one of two modes:

- **OpenVPN GUI**: if `openvpn-gui.exe` is found and the profile is in an OpenVPN GUI config folder, the plugin asks it to connect (`openvpn-gui.exe --command connect <profile>`). OpenVPN GUI then handles the username, password and tray icon.
- **Console**: otherwise, the plugin runs `openvpn.exe --config <file>` as administrator. Windows shows an elevation prompt (UAC), then a console window opens, where OpenVPN asks for the username and password if the profile needs them. Closing this window stops the VPN.

Disconnecting follows the mode of the last connection: `disconnect_all` for OpenVPN GUI, or stopping the `openvpn.exe` process (with a UAC prompt) in console mode.

### Screenshots

<img width="676" height="202" alt="image" src="https://github.com/user-attachments/assets/6ae8006c-c948-4b87-845c-d3b887a8fb28" />

More soon

## Configuration

The configuration file is optional. It lives in:

```
%APPDATA%\OpenVPN-FlowLauncher\config.json
```

Type `vpn config` to create and open it. Example:

```json
{
  "profile_folders": ["D:\\vpn", "C:\\Users\\me\\OpenVPN\\config"],
  "mode": "auto",
  "openvpn_exe": "C:\\Program Files\\OpenVPN\\bin\\openvpn.exe",
  "openvpn_gui_exe": "C:\\Program Files\\OpenVPN\\bin\\openvpn-gui.exe"
}
```

| Key | Purpose | Default |
| --- | --- | --- |
| `profile_folders` | Folders to search for `.ovpn` files. Environment variables (`%USERPROFILE%`) and `~` are expanded. | OpenVPN GUI folders |
| `mode` | `auto`: OpenVPN GUI when possible, otherwise console. `gui`: OpenVPN GUI only (nothing happens if the profile is not in its folders). `console`: always `openvpn.exe`. | `auto` |
| `openvpn_exe` | Path to `openvpn.exe` | `Program Files\OpenVPN\bin` |
| `openvpn_gui_exe` | Path to `openvpn-gui.exe` | `Program Files\OpenVPN\bin` |

In a JSON file, each `\` in a Windows path is written `\\`.

### Saved state

The plugin keeps the last profile used and the connection mode in `%APPDATA%\OpenVPN-FlowLauncher\state.json`. This file is used by `reconnect`, `pause` and `disconnect`.

## Troubleshooting

- **"No .ovpn profile found"**: the subtitle shows the folders that were searched. Check that they exist and contain `.ovpn` files, or add your folders to `profile_folders`.
- **Nothing happens in `gui` mode**: the profile is not in an OpenVPN GUI folder. Move it to `%USERPROFILE%\OpenVPN\config` or switch to `auto` mode.
- **`reconnect` or `pause` do nothing**: no profile has been started from the plugin yet, or the last profile was moved or deleted.
- **Rejected files**: for safety, the plugin ignores paths that contain a double quote, a backtick or a line break.

## Structure

```
.
├── plugin.json      # Flow Launcher manifest (keyword, version, entry point)
├── main.py          # Plugin code (Flow Launcher JSON-RPC protocol)
└── assets/icon.png  # Icon shown in the results
```
