# SilentNet / PussyRAT Remover

This repository contains `remover.py`, a Windows-focused Python tool for detecting and removing malware-related Java archives commonly associated with SilentNet and PussyRAT.

## What it does

- Scans Minecraft mod directories and other common archive paths for suspicious `.jar`, `.litemod`, and `.zip` files.
- Detects malware via heuristics such as:
  - SilentNet / PussyRAT branding strings
  - Skidfuscator / anti-skid obfuscation markers
  - Braille decoy arrays
  - Ethereum / Web3 RPC indicators
  - Session-token theft methods
  - Reflection, process spawning, and custom classloader usage
- Removes malicious scheduled tasks, persistence folders, Defender exclusions, registry run keys, and temporary files.
- Optionally invalidates launcher account cache files to force a fresh Minecraft login.

## Requirements

- Python 3.11 or newer
- Windows OS
- No additional packages are required

The `requirements.txt` file is intentionally empty because `remover.py` only uses Python standard library modules.

## How to run

1. Open PowerShell or Command Prompt.
2. Navigate to the repository folder:

```powershell
cd C:\Users\finn-\Desktop\views
```

3. Run the script with Python:

```powershell
python remover.py
```

4. Follow the on-screen prompts.

## Recommended usage

- Run as Administrator for the most complete cleanup.
- Close Minecraft before scanning.
- Save any work from other Java applications before allowing the tool to terminate `javaw.exe` processes.

## Notes

- This tool is designed for manual use and interactive cleanup.
- It is not a replacement for a full antivirus scan.
- Always review detected files before deleting them if you are unsure.

## Disclaimer

Use this tool at your own risk. It is intended to help clean up infected Minecraft mod environments and related malware traces.
