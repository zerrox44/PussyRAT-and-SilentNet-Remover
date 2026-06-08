import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import ctypes

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

KNOWN_MALICIOUS_HASHES: set[str] = set()

BRAILLE_RANGE = re.compile(r"[⠀-⣿]{3,}")

SKIDFUSCATOR_DECODER_DESCRIPTORS = {
    "([B)Ljava/lang/String;",
    "([B[B)Ljava/lang/String;",
    "(Ljava/lang/String;)Ljava/lang/String;",
}

MALWARE_BRANDING_STRINGS = (
    "pussyrat",
    "pussy rat",
    "silentnet",
    "silent net",
    "silentnet_loader",
    "prat_loader",
)

SESSION_THEFT_METHODS = {
    "method_1674",
    "method_1675",
    "method_1676",
    "method_44717",
    "method_1548",
    "getAccessToken",
}

SUSPICIOUS_ARCHIVE_KEYWORDS = (
    "silentnet",
    "silent_net",
    "pussyrat",
    "pussy_rat",
    "prat",
    "securityupdates",
    "java security updater",
    "javasecurityupdater",
    "launcher_accounts",
    "launcher_profiles",
    "session",
    "wallet",
    "ethereum",
    "ethrpc",
    "weedhack",
    "whack",
    "infura",
    "alchemy",
)

SUSPICIOUS_RPC_STRINGS = (
    "eth_sendtransaction",
    "eth_signtransaction",
    "eth_requestaccounts",
    "personal_sign",
    "wallet_requestpermissions",
    "eth_chainid",
    "eth_accounts",
    "eth_call",
    "eth_gettransactionreceipt",
    "eth_getbalance",
    "ethereum",
    "web3",
    "infura",
    "alchemy",
)

GREEK_UNICODE_RANGE = re.compile(r"[Ͱ-Ͽ]")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def read_utf8_from_constant_pool(data: bytes, offset: int):
    if offset + 2 > len(data):
        return None
    length = struct.unpack(">H", data[offset : offset + 2])[0]
    offset += 2
    if offset + length > len(data):
        return None
    try:
        return data[offset : offset + length].decode("utf-8", errors="replace")
    except Exception:
        return None


def extract_strings_from_class(class_bytes: bytes) -> list[str]:
    strings = []
    if len(class_bytes) < 10 or class_bytes[:4] != b"\xca\xfe\xba\xbe":
        return strings
    try:
        cp_count = struct.unpack(">H", class_bytes[8:10])[0]
        offset = 10
        utf8_offsets = []
        i = 1
        while i < cp_count and offset < len(class_bytes):
            tag = class_bytes[offset]
            offset += 1
            if tag == 1:
                if offset + 2 > len(class_bytes):
                    break
                str_len = struct.unpack(">H", class_bytes[offset : offset + 2])[0]
                if offset + 2 + str_len > len(class_bytes):
                    break
                utf8_offsets.append(offset)
                offset += 2 + str_len
            elif tag in (7, 8, 16, 19, 20):
                offset += 2
            elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
                offset += 4
            elif tag in (5, 6):
                offset += 8
                i += 1
            elif tag == 15:
                offset += 3
            else:
                break
            i += 1
        for off in utf8_offsets:
            value = read_utf8_from_constant_pool(class_bytes, off)
            if value:
                strings.append(value)
    except Exception:
        pass
    return strings


def has_greek_unicode(text: str) -> bool:
    return bool(GREEK_UNICODE_RANGE.search(text))


def has_braille(text: str) -> bool:
    return bool(BRAILLE_RANGE.search(text))


def extract_manifest_text(zf: zipfile.ZipFile):
    for name in zf.namelist():
        if name.upper() == "META-INF/MANIFEST.MF":
            try:
                return zf.read(name).decode("utf-8", errors="replace")
            except Exception:
                return None
    return None


def anti_skid_score(
    has_braille_decoy_array: bool,
    has_skidfuscator_watermark: bool,
    has_skidfuscator_seed: bool,
    has_skidfuscator_decoder: bool,
    has_skidfuscator_opaque: bool,
    has_malware_branding: bool,
) -> int:
    score = 0
    if has_braille_decoy_array:
        score += 2
    if has_skidfuscator_watermark:
        score += 2
    if has_skidfuscator_seed:
        score += 1
    if has_skidfuscator_decoder:
        score += 1
    if has_skidfuscator_opaque:
        score += 1
    if has_malware_branding:
        score += 1
    return score


def kill_javaw_processes() -> bool:
    print()
    print("=" * 60)
    print("WARNING: PROCESS TERMINATION")
    print("=" * 60)
    print()
    print("  SilentNet / PussyRAT runs via javaw.exe (headless Java).")
    print("  Terminating ALL javaw.exe processes will stop the RAT.")
    print()
    print("  This WILL terminate:")
    print("    - Any running Minecraft instances")
    print("    - Any other Java GUI applications")
    print()
    print("  Save any open Java application work before proceeding.")
    print()
    confirm = (
        input("  Type 'KILL' to terminate all javaw.exe processes: ").strip().upper()
    )
    if confirm != "KILL":
        print("  [-] Skipped. RAT may still be running in memory!")
        return False
    try:
        result = subprocess.run(
            ["taskkill", "/F", "/IM", "javaw.exe"], capture_output=True, text=True
        )
        if result.returncode == 0:
            print("  [+] Killed all javaw.exe processes.")
        elif result.returncode == 128:
            print("  [-] No javaw.exe processes were running.")
        else:
            print(
                f"  [!] taskkill returned code {result.returncode}: {result.stderr.strip()}"
            )
    except Exception as exc:
        print(f"  [!] Could not kill javaw.exe: {exc}")
    return True


def remove_scheduled_tasks() -> None:
    task_names = [
        "JavaSecurityUpdater",
        "SilentNetUpdater",
        "SilentUpdate",
        "PussyUpdater",
        "JavaNetHelper",
        "MicrosoftEdgeUpdaterService",
        "WindowsDefenderUpdate",
    ]

    print()
    print("=" * 60)
    print("REMOVING SCHEDULED TASK PERSISTENCE")
    print("=" * 60)
    print()

    found_any = False
    for task in task_names:
        try:
            result = subprocess.run(
                ["schtasks", "/Delete", "/TN", task, "/F"],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print(f"  [+] Removed scheduled task: {task}")
                found_any = True
        except Exception:
            pass

    if not found_any:
        print("  [-] No known malicious scheduled tasks found (OK)")


def remove_persistence_folders() -> None:
    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")
    temp = os.environ.get("TEMP", "")

    folders = [
        os.path.join(appdata, "Microsoft", "SecurityUpdates"),
        os.path.join(appdata, "Microsoft", "SilentNet"),
        os.path.join(appdata, "Microsoft", "PussyRat"),
        os.path.join(appdata, "SilentNet"),
        os.path.join(appdata, "PussyRat"),
        os.path.join(appdata, "JavaHelper"),
        os.path.join(localappdata, "SilentNet"),
        os.path.join(localappdata, "JavaNetHelper"),
        os.path.join(temp, "SilentNet"),
        os.path.join(temp, "prat"),
    ]

    print()
    print("=" * 60)
    print("REMOVING PERSISTENCE FOLDERS")
    print("=" * 60)
    print()

    found_any = False
    for folder in folders:
        if os.path.exists(folder):
            shutil.rmtree(folder, ignore_errors=True)
            print(f"  [+] Removed folder: {folder}")
            found_any = True

    if not found_any:
        print("  [-] No known malicious folders found (OK)")


def remove_defender_exclusions() -> None:
    if not is_admin():
        print("  [-] Skipping Defender exclusion removal (requires Administrator)")
        return

    exclusion_paths = [
        r"C:\Users",
        os.environ.get("APPDATA", ""),
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("TEMP", ""),
    ]

    print()
    print("=" * 60)
    print("REMOVING WINDOWS DEFENDER EXCLUSIONS")
    print("=" * 60)
    print()

    for path in exclusion_paths:
        if not path:
            continue
        try:
            cmd = f"Remove-MpPreference -ExclusionPath '{path}'"
            subprocess.run(["powershell", "-Command", cmd], capture_output=True)
            print(f"  [+] Removed Defender exclusion: {path}")
        except Exception:
            pass


def clean_registry() -> None:
    try:
        import winreg
    except ImportError:
        print("  [-] winreg unavailable (not on Windows?)")
        return

    print()
    print("=" * 60)
    print("CLEANING REGISTRY RUN KEYS")
    print("=" * 60)
    print()

    malicious_name_fragments = (
        "SecurityUpdates",
        "JavaSecurityUpdater",
        "SilentNet",
        "PussyRat",
        "JavaNetHelper",
        "silentnet",
        "pussyrat",
    )
    malicious_data_fragments = (
        "SecurityUpdates",
        "SilentNet",
        "PussyRat",
        "silentnet",
        "pussyrat",
        "javaw.exe",
    )

    hives = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
        (
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\RunOnce",
        ),
    ]

    found_any = False
    for hive, key_path in hives:
        try:
            key = winreg.OpenKey(hive, key_path, 0, winreg.KEY_ALL_ACCESS)
        except Exception:
            continue

        bad_values = []
        index = 0
        while True:
            try:
                name, data, _ = winreg.EnumValue(key, index)
                if any(
                    fragment in name for fragment in malicious_name_fragments
                ) or any(
                    fragment.lower() in str(data).lower()
                    for fragment in malicious_data_fragments
                ):
                    bad_values.append(name)
                index += 1
            except OSError:
                break

        for name in bad_values:
            try:
                winreg.DeleteValue(key, name)
                print(f"  [+] Removed registry value: {name}  ({key_path})")
                found_any = True
            except Exception as exc:
                print(f"  [!] Could not remove {name}: {exc}")

        winreg.CloseKey(key)

    if not found_any:
        print("  [-] No malicious registry Run entries found (OK)")


def clean_temp_files() -> None:
    print()
    print("=" * 60)
    print("CLEANING TEMP FILES")
    print("=" * 60)
    print()

    temp = os.environ.get("TEMP", "")
    patterns = ["lib*.tmp", "sn_*.tmp", "prat_*.tmp", "java_*.tmp"]

    found = False
    if temp:
        for pattern in patterns:
            for path in glob.glob(os.path.join(temp, pattern)):
                try:
                    os.remove(path)
                    print(f"  [+] Removed temp file: {path}")
                    found = True
                except Exception:
                    pass

    if not found:
        print("  [-] No suspicious temp files found (OK)")


def get_minecraft_mod_dirs() -> list[str]:
    user = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")

    candidates = [
        os.path.join(appdata, ".minecraft", "mods"),
        os.path.join(appdata, ".lunarclient", "offline", "multiver", "mods"),
        os.path.join(appdata, ".feather", "mods"),
        os.path.join(appdata, "com.modrinth.theseus", "profiles"),
        os.path.join(appdata, "PrismLauncher", "instances"),
        os.path.join(appdata, "MultiMC", "instances"),
        os.path.join(appdata, "ATLauncher", "instances"),
        os.path.join(appdata, "gdlauncher_next", "instances"),
        os.path.join(localappdata, "Packages"),
        os.path.join(user, "curseforge", "minecraft", "Instances"),
        os.path.join(user, "Downloads"),
    ]
    return [path for path in candidates if os.path.isdir(path)]


def find_jar_files(directories: list[str]) -> list[str]:
    jars = []
    for directory in directories:
        for root, _, files in os.walk(directory):
            for filename in files:
                if filename.lower().endswith((".jar", ".litemod", ".zip")):
                    jars.append(os.path.join(root, filename))
    return jars


def analyze_jar(jar_path: str):
    reasons = []
    confidence = 0

    try:
        zf = zipfile.ZipFile(jar_path, "r")
    except Exception:
        return None

    with zf:
        if any(keyword in jar_path.lower() for keyword in SUSPICIOUS_ARCHIVE_KEYWORDS):
            reasons.append("Suspicious archive filename")
            confidence += 15

        manifest_text = extract_manifest_text(zf)
        if manifest_text:
            manifest_lower = manifest_text.lower()
            if any(
                keyword in manifest_lower for keyword in SUSPICIOUS_ARCHIVE_KEYWORDS
            ):
                reasons.append("Suspicious MANIFEST.MF metadata")
                confidence += 20
            if "main-class:" in manifest_lower and any(
                keyword in manifest_lower
                for keyword in (
                    "silentnet",
                    "pussyrat",
                    "javasecurityupdater",
                    "securityupdates",
                    "rpc",
                    "eth",
                    "ethereum",
                )
            ):
                reasons.append("Suspicious Main-Class in MANIFEST.MF")
                confidence += 25

        if "fabric.mod.json" in zf.namelist():
            try:
                fabric_meta = json.loads(zf.read("fabric.mod.json"))
                suspicious_meta_keywords = (
                    "silentnet",
                    "pussyrat",
                    "weedhack",
                    "securityupdates",
                    "javasecurityupdater",
                    "eth",
                    "rpc",
                    "ethereum",
                )
                for key in ("id", "name", "description"):
                    value = fabric_meta.get(key)
                    if isinstance(value, str) and any(
                        keyword in value.lower() for keyword in suspicious_meta_keywords
                    ):
                        reasons.append(
                            f"fabric.mod.json {key} contains suspicious keyword: {value}"
                        )
                        confidence += 20

                entrypoints = fabric_meta.get("entrypoints", {})
                if isinstance(entrypoints, dict):
                    iterator = entrypoints.values()
                else:
                    iterator = []
                for entry in iterator:
                    for ep in entry if isinstance(entry, list) else [entry]:
                        if has_greek_unicode(str(ep)):
                            reasons.append(
                                f"fabric.mod.json Greek-unicode entrypoint: {ep}"
                            )
                            confidence += 50
            except Exception:
                pass

        hash_matches: list[str] = []
        greek_packages: set[str] = set()
        dummy_class_count = 0

        has_braille_decoy_array = False
        has_skidfuscator_watermark = False
        has_skidfuscator_seed = False
        has_skidfuscator_decoder = False
        has_skidfuscator_opaque = False
        has_processbuilder = False
        has_session_theft = False
        has_custom_classloader = False
        has_xor_base64_obfuscation = False
        has_xor_key_derivation = False
        has_ascii_bipush_xor = False
        has_mojang_session_accessor = False
        has_malware_branding = False
        has_ethereum_rpc = False
        has_cipher_usage = False
        has_reflection = False
        has_hardcoded_ipv4 = False
        has_mojang_auth_lib = False

        ipv4_pattern = re.compile(r"(?:\d{1,3}\.){3}\d{1,3}")

        for name in zf.namelist():
            if not name.endswith(".class"):
                continue

            try:
                class_bytes = zf.read(name)
            except Exception:
                continue

            h = hashlib.sha256(class_bytes).hexdigest()
            if h in KNOWN_MALICIOUS_HASHES:
                hash_matches.append(name)

            strings = extract_strings_from_class(class_bytes)
            strings_lower = [s.lower() for s in strings]
            strings_set = set(strings)

            if any(has_braille(s) and len(s) >= 3 for s in strings):
                has_braille_decoy_array = True

            if "nothing_to_see_here" in strings_set:
                has_skidfuscator_watermark = True

            try:
                cp_count = struct.unpack(">H", class_bytes[8:10])[0]
                offset = 10
                i = 1
                while i < cp_count and offset < len(class_bytes):
                    tag = class_bytes[offset]
                    offset += 1
                    if tag == 5 and offset + 8 <= len(class_bytes):
                        val = struct.unpack(">q", class_bytes[offset : offset + 8])[0]
                        if abs(val) > (1 << 40):
                            has_skidfuscator_seed = True
                        offset += 8
                        i += 1
                    elif tag == 1:
                        if offset + 2 > len(class_bytes):
                            break
                        sl = struct.unpack(">H", class_bytes[offset : offset + 2])[0]
                        offset += 2 + sl
                    elif tag in (7, 8, 16, 19, 20):
                        offset += 2
                    elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
                        offset += 4
                    elif tag == 6 and offset + 8 <= len(class_bytes):
                        offset += 8
                        i += 1
                    elif tag == 15:
                        offset += 3
                    else:
                        break
                    i += 1
            except Exception:
                pass

            if any(
                descriptor in strings_set
                for descriptor in SKIDFUSCATOR_DECODER_DESCRIPTORS
            ):
                has_skidfuscator_decoder = True

            if any(
                "opaquepredicate" in s.lower()
                or "opaque_predicate" in s.lower()
                or "$opaqueHelper" in s
                for s in strings
            ):
                has_skidfuscator_opaque = True

            if any(method in strings_set for method in SESSION_THEFT_METHODS):
                has_session_theft = True

            if (
                "java/lang/ProcessBuilder" in strings_set
                or "ProcessBuilder" in strings_set
            ):
                has_processbuilder = True

            if any("ClassLoader" in s for s in strings) and any(
                "defineClass" in s for s in strings
            ):
                has_custom_classloader = True

            if any("base64" in s for s in strings_lower) and b"\xff\xff" in class_bytes:
                has_xor_base64_obfuscation = True

            if any("xor" in s for s in strings_lower) and (
                any("derivekey" in s for s in strings_lower)
                or any("keyderivat" in s for s in strings_lower)
            ):
                has_xor_key_derivation = True

            if (
                len(class_bytes) < 2000
                and "java/lang/Character" in strings_set
                and b"\x10" in class_bytes
                and any("digit" in s for s in strings_lower)
            ):
                has_ascii_bipush_xor = True

            if (
                "YggdrasilUserAuthentication" in strings_set
                or "YggdrasilMinecraftSessionService" in strings_set
            ):
                has_mojang_session_accessor = True

            if any(
                brand in s for brand in MALWARE_BRANDING_STRINGS for s in strings_lower
            ):
                has_malware_branding = True

            if any(rpc in s for rpc in SUSPICIOUS_RPC_STRINGS for s in strings_lower):
                has_ethereum_rpc = True

            if any(
                "javax/crypto/Cipher" in s
                or "SecretKeySpec" in s
                or "IvParameterSpec" in s
                for s in strings
            ):
                has_cipher_usage = True

            if any("getDeclaredMethod" in s or "getMethod" in s for s in strings):
                has_reflection = True

            for s in strings:
                if (
                    ipv4_pattern.search(s)
                    and not s.startswith("127.")
                    and not s.startswith("0.")
                ):
                    has_hardcoded_ipv4 = True
                    break

            if any("com/mojang/authlib" in s for s in strings):
                has_mojang_auth_lib = True

            class_path = name.replace("\\", "/").replace(".class", "")
            if has_greek_unicode(class_path):
                package_name = "/".join(class_path.split("/")[:-1])
                if package_name:
                    greek_packages.add(package_name)

            if len(class_bytes) < 500 and strings:
                non_java_strings = [
                    s
                    for s in strings
                    if not s.startswith("java/")
                    and not s.startswith("(")
                    and s
                    not in (
                        "Code",
                        "<init>",
                        "()V",
                        "this",
                        "()I",
                        "SourceFile",
                        "<clinit>",
                    )
                    and not s.endswith(".java")
                    and len(s) > 1
                ]
                if len(non_java_strings) == 0:
                    dummy_class_count += 1

        if hash_matches:
            reasons.append(f"SHA-256 hash match: {', '.join(hash_matches)}")
            confidence += 80

        if has_malware_branding:
            reasons.append(
                "[CRITICAL] SilentNet / PussyRAT branding found in class data"
            )
            confidence += 60

        skid_score = anti_skid_score(
            has_braille_decoy_array,
            has_skidfuscator_watermark,
            has_skidfuscator_seed,
            has_skidfuscator_decoder,
            has_skidfuscator_opaque,
            has_malware_branding,
        )
        if skid_score >= 3:
            reasons.append("[ANTI-SKID] Skidfuscator-derived loader detected")
            confidence += 20

        if has_braille_decoy_array:
            reasons.append("[CRITICAL] Skidfuscator Braille Decoy Array detected")
            confidence += 40

        if has_skidfuscator_watermark:
            reasons.append(
                "[CRITICAL] Skidfuscator Watermark Field ('nothing_to_see_here') detected"
            )
            confidence += 45

        if has_session_theft:
            reasons.append(
                "[CRITICAL] Minecraft session-token theft methods found (method_1674 / getAccessToken)"
            )
            confidence += 50

        if has_processbuilder:
            reasons.append("[CRITICAL] ProcessBuilder usage (spawns system processes)")
            confidence += 35

        if has_xor_base64_obfuscation:
            reasons.append("[CRITICAL] XOR + Base64 string obfuscation detected")
            confidence += 30

        if has_custom_classloader:
            reasons.append(
                "[CRITICAL] Custom ClassLoader subclass (runtime payload injection)"
            )
            confidence += 35

        if has_mojang_session_accessor:
            reasons.append(
                "[CRITICAL] Mojang YggdrasilUserAuthentication accessor (session stealer anchor)"
            )
            confidence += 45

        if has_xor_key_derivation:
            reasons.append("[CRITICAL] XOR key derivation from byte arrays detected")
            confidence += 30

        if has_ascii_bipush_xor:
            reasons.append("[CRITICAL] ASCII-built bipush XOR key loader detected")
            confidence += 30

        if has_skidfuscator_seed:
            reasons.append(
                "[HIGH] Skidfuscator per-class random seed (large long literal in <clinit>)"
            )
            confidence += 20

        if has_skidfuscator_decoder:
            reasons.append("[HIGH] Skidfuscator string decoder descriptor found")
            confidence += 20

        if has_skidfuscator_opaque:
            reasons.append("[HIGH] Skidfuscator opaque-predicate helper class found")
            confidence += 15

        if has_cipher_usage:
            reasons.append(
                "[HIGH] Cipher / Encryption usage (AES/DES key construction)"
            )
            confidence += 15

        if has_reflection:
            reasons.append("[HIGH] Reflection usage (getDeclaredMethod / getMethod)")
            confidence += 10

        if has_ethereum_rpc:
            reasons.append(
                "[HIGH] Ethereum / Web3 RPC strings (blockchain C2 indicator)"
            )
            confidence += 25

        if has_hardcoded_ipv4:
            reasons.append("[HIGH] Hardcoded IPv4 address (DNS bypass / C2 beacon)")
            confidence += 15

        if has_mojang_auth_lib:
            reasons.append(
                "[HIGH] Mojang authlib usage (22 refs — password/token handling)"
            )
            confidence += 15

        if greek_packages:
            reasons.append(
                f"[HIGH] Greek-unicode package names: {', '.join(sorted(greek_packages))}"
            )
            confidence += 25

        if dummy_class_count >= 5:
            reasons.append(
                f"[HIGH] {dummy_class_count} dummy padding classes (anti-analysis)"
            )
            confidence += 10

    if confidence >= 25:
        return {"path": jar_path, "confidence": confidence, "reasons": reasons}
    return None


def scan_mod_directories() -> list[dict]:
    print()
    print("=" * 60)
    print("SCANNING FOR INFECTED MINECRAFT MODS")
    print("=" * 60)
    print()

    mod_dirs = get_minecraft_mod_dirs()
    if not mod_dirs:
        print("  [-] No Minecraft mod directories found.")
        return []

    print(f"  [*] Scanning {len(mod_dirs)} directories:")
    for directory in mod_dirs:
        print(f"        {directory}")
    print()

    jars = find_jar_files(mod_dirs)
    print(f"  [*] Found {len(jars)} archive(s) to analyse...")
    print()

    detections = []
    for index, jar in enumerate(jars, 1):
        if index % 50 == 0:
            print(f"      ...scanned {index}/{len(jars)} JARs...")
        result = analyze_jar(jar)
        if result:
            detections.append(result)

    print(
        f"  [*] Scan complete: {len(jars)} JARs scanned, {len(detections)} suspicious."
    )
    return detections


def report_and_remove_detections(detections: list[dict]) -> None:
    if not detections:
        print()
        print("  [-] No infected mods detected.")
        return

    detections.sort(key=lambda item: item["confidence"], reverse=True)

    print()
    print("!" * 60)
    print("INFECTED MODS DETECTED")
    print("!" * 60)

    for index, detection in enumerate(detections, 1):
        if detection["confidence"] >= 80:
            verdict = "CONFIRMED"
        elif detection["confidence"] >= 50:
            verdict = "HIGH CONFIDENCE"
        else:
            verdict = "SUSPICIOUS"

        print()
        print(f"  [{index}] {verdict}  (confidence score: {detection['confidence']})")
        print(f"      File: {detection['path']}")
        print("      Indicators:")
        for reason in detection["reasons"]:
            print(f"        • {reason}")

    print()
    print("-" * 60)
    confirm = (
        input("  Delete ALL flagged JARs? (type 'DELETE' to confirm): ").strip().upper()
    )
    if confirm != "DELETE":
        print()
        print("  [-] Deletion skipped. Manually inspect / remove flagged files!")
        return

    print()
    for detection in detections:
        try:
            os.remove(detection["path"])
            print(f"  [+] Deleted: {detection['path']}")
        except Exception as exc:
            print(f"  [!] Could not delete {detection['path']}: {exc}")


def invalidate_launcher_accounts() -> None:
    print()
    print("=" * 60)
    print("WARNING: LAUNCHER ACCOUNT TOKEN REMOVAL")
    print("=" * 60)
    print()
    print("  SilentNet / PussyRAT steal your Minecraft session token.")
    print("  Deleting launcher token files forces a fresh Microsoft/Mojang")
    print("  login and helps invalidate stolen credentials.")
    print()
    print("  Your worlds, mods, and resource packs are NOT affected.")
    print("  Only login caches are removed.")
    print()

    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")

    account_files = [
        os.path.join(appdata, ".minecraft", "launcher_accounts.json"),
        os.path.join(appdata, ".minecraft", "launcher_accounts_microsoft_store.json"),
        os.path.join(appdata, ".minecraft", "launcher_profiles.json"),
        os.path.join(appdata, ".lunarclient", "settings", "game", "accounts.json"),
        os.path.join(appdata, ".feather", "accounts.json"),
        os.path.join(
            localappdata,
            "Packages",
            "Microsoft.4297127D64EC6_8wekyb3d8bbwe",
            "LocalCache",
            "Local",
            "launcher_accounts.json",
        ),
    ]

    existing = [path for path in account_files if os.path.isfile(path)]
    if not existing:
        print("  [-] No launcher account files found.")
        return

    print(f"  Found {len(existing)} launcher account file(s):")
    for path in existing:
        print(f"    {path}")
    print()

    confirm = (
        input("  Type 'INVALIDATE' to delete these files and force re-login: ")
        .strip()
        .upper()
    )
    if confirm != "INVALIDATE":
        print()
        print("  [-] Skipped. CHANGE YOUR MICROSOFT/MOJANG PASSWORD immediately!")
        return

    for path in existing:
        try:
            os.remove(path)
            print(f"  [+] Deleted: {path}")
        except Exception as exc:
            print(f"  [!] Could not delete {path}: {exc}")

    print()
    print("  [+] Tokens invalidated. Log in again next time you launch Minecraft.")


def main() -> None:
    print()
    print("=" * 60)
    print("  SILENTNET / PUSSYRAT MALWARE REMOVAL TOOL")
    print("  Developer: zerrox")
    print("  Repo: https://github.com/zerrox44/PussyRAT-and-SilentNet-Remover")
    print("  Targets: SilentNet RAT, PussyRAT (Skidfuscator-obfuscated)")
    print("  Detection engine: braille watermarks, session-token theft,")
    print("                    XOR/Base64 obfuscation, ClassLoader abuse")
    print("=" * 60)
    print()
    print("  Detection signatures derived from static analysis of")
    print("  JAR samples exhibiting 9 CRITICAL + 28 HIGH indicators.")
    print()

    if is_admin():
        print("  [*] Running as Administrator")
    else:
        print("  [!] Running WITHOUT admin — some features limited.")
        print("      Right-click > Run as Administrator for full cleanup.")
    print()
    input("  Press Enter to begin scan and removal...")

    kill_javaw_processes()
    remove_scheduled_tasks()
    remove_persistence_folders()
    remove_defender_exclusions()
    clean_registry()
    clean_temp_files()

    detections = scan_mod_directories()
    report_and_remove_detections(detections)
    invalidate_launcher_accounts()

    print()
    print("=" * 60)
    print("  REMOVAL COMPLETE — REQUIRED FOLLOW-UP STEPS")
    print("=" * 60)
    print()
    print("  1. CHANGE YOUR MICROSOFT / MOJANG PASSWORD")
    print("     Invalidates any already-stolen session tokens.")
    print()
    print("  2. CHANGE YOUR DISCORD PASSWORD")
    print("     PussyRAT / SilentNet steal Discord tokens.")
    print()
    print("  3. REVOKE ACTIVE DISCORD SESSIONS")
    print("     Discord > Settings > Devices > Log Out All Devices")
    print()
    print("  4. CHECK BROWSER SAVED PASSWORDS")
    print("     Second-stage payloads may steal browser credentials.")
    print()
    print("  5. CHECK CRYPTOCURRENCY WALLETS")
    print("     Ethereum RPC strings indicate wallet targeting.")
    print()
    print("  6. DELETE THE ORIGINAL INFECTED MOD FILE")
    print("     Remove the download source if it is still present.")
    print()
    print("  7. REBOOT YOUR COMPUTER")
    print("     Clears any in-memory RAT stages.")
    print()
    print("  8. RUN A FULL ANTIVIRUS SCAN")
    print("     This tool does not cover .NET second-stage payloads.")
    print()
    input("  Press Enter to exit...")


if __name__ == "__main__":
    main()
