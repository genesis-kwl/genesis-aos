"""
Genesis Machine Lock — Binds Genesis to a specific Mac.

On first run: registers the hardware UUID and sets a Founder passphrase.
On every subsequent run: verifies the hardware matches.
On wrong hardware: prompts for the Founder passphrase. Correct → re-registers.

The lock file stores salted hashes only — not raw values.

Usage:
    from core.machine_lock import verify_machine
    verify_machine()  # raises SystemExit if wrong machine and wrong passphrase

CLI:
    python3 -m core.machine_lock                # verify
    python3 -m core.machine_lock --set-pass     # change passphrase
"""

import getpass
import hashlib
import json
import subprocess
import sys
from pathlib import Path

LOCK_FILE = Path.home() / "AI" / ".machine_lock"
UUID_CACHE = Path.home() / "AI" / ".machine_uuid_cache"
SALT = "genesis-sovereign-aos-2026"
PASS_SALT = "genesis-founder-passphrase-2026"
MAX_ATTEMPTS = 3


def _get_hardware_uuid() -> str:
    """Read this Mac's hardware UUID. Tries ioreg, system_profiler, sysctl."""
    # Method 1: ioreg (fastest, but fails under launchd without IOKit access)
    try:
        result = subprocess.run(
            ["ioreg", "-d2", "-c", "IOPlatformExpertDevice"],
            capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.splitlines():
            if "IOPlatformUUID" in line:
                uuid = line.split('"')[-2]
                if uuid and len(uuid) > 10:
                    UUID_CACHE.write_text(uuid)
                    return uuid
    except Exception:
        pass

    # Method 2: system_profiler (works under launchd)
    try:
        result = subprocess.run(
            ["system_profiler", "SPHardwareDataType"],
            capture_output=True, text=True, timeout=10,
        )
        for line in result.stdout.splitlines():
            if "UUID" in line or "Hardware UUID" in line:
                parts = line.strip().split(": ")
                if len(parts) == 2:
                    uuid = parts[1].strip()
                    if uuid and len(uuid) > 10:
                        UUID_CACHE.write_text(uuid)
                        return uuid
    except Exception:
        pass

    # Method 3: sysctl kern.uuid (last resort)
    try:
        result = subprocess.run(
            ["sysctl", "-n", "kern.uuid"],
            capture_output=True, text=True, timeout=5,
        )
        uuid = result.stdout.strip()
        if uuid and len(uuid) > 10:
            UUID_CACHE.write_text(uuid)
            return uuid
    except Exception:
        pass

    # Method 4: cached UUID (fallback for launchd where all methods above fail)
    try:
        uuid = UUID_CACHE.read_text().strip()
        if uuid and len(uuid) > 10:
            return uuid
    except Exception:
        pass

    return ""


def _hash_uuid(uuid: str) -> str:
    """One-way hash of the hardware UUID."""
    return hashlib.sha256(f"{SALT}:{uuid}".encode()).hexdigest()


def _hash_passphrase(passphrase: str) -> str:
    """One-way hash of the Founder passphrase."""
    return hashlib.sha256(f"{PASS_SALT}:{passphrase}".encode()).hexdigest()


def _read_lock() -> dict:
    try:
        return json.loads(LOCK_FILE.read_text())
    except Exception:
        return {}


def _write_lock(data: dict) -> None:
    LOCK_FILE.chmod(0o600)  # unlock for writing
    LOCK_FILE.write_text(json.dumps(data, indent=2))
    LOCK_FILE.chmod(0o400)  # lock back down


def _prompt_passphrase(prompt: str = "Founder passphrase: ") -> str:
    """Read passphrase from stdin without echo."""
    return getpass.getpass(prompt)


def _set_passphrase_in_keychain(passphrase: str) -> None:
    """Store passphrase hash in Keychain as backup verification."""
    subprocess.run(
        ["security", "add-generic-password", "-a", "genesis",
         "-s", "GENESIS_FOUNDER_PASS_HASH", "-w", _hash_passphrase(passphrase), "-U"],
        capture_output=True, timeout=5,
    )


def register_machine(passphrase: str = None) -> None:
    """Register this machine with a Founder passphrase."""
    uuid = _get_hardware_uuid()
    if not uuid:
        print("ERROR: Could not read hardware UUID. Cannot register.")
        sys.exit(1)

    if passphrase is None:
        print("Genesis Machine Lock — First time setup")
        print("Set a passphrase to prove you're the Founder on a new machine.")
        passphrase = _prompt_passphrase("Set passphrase: ")
        confirm = _prompt_passphrase("Confirm passphrase: ")
        if passphrase != confirm:
            print("ERROR: Passphrases don't match.")
            sys.exit(1)
        if len(passphrase) < 4:
            print("ERROR: Passphrase too short (min 4 characters).")
            sys.exit(1)

    lock_data = {
        "machine_hash": _hash_uuid(uuid),
        "passphrase_hash": _hash_passphrase(passphrase),
        "registered": True,
        "note": "Genesis is bound to this machine. Founder passphrase can re-register.",
    }

    if LOCK_FILE.exists():
        LOCK_FILE.chmod(0o600)
    LOCK_FILE.write_text(json.dumps(lock_data, indent=2))
    LOCK_FILE.chmod(0o400)
    _set_passphrase_in_keychain(passphrase)
    print(f"Machine registered. Lock file: {LOCK_FILE}")


def _attempt_passphrase_override(lock_data: dict) -> bool:
    """
    Wrong machine detected. Give the Founder a chance to prove identity.
    Returns True if passphrase correct (and re-registers this machine).
    """
    stored_hash = lock_data.get("passphrase_hash")
    if not stored_hash:
        return False

    print()
    print("=" * 60)
    print("GENESIS — UNRECOGNIZED MACHINE")
    print("This hardware doesn't match the registered machine.")
    print(f"You have {MAX_ATTEMPTS} attempts to verify as Founder.")
    print("=" * 60)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            passphrase = _prompt_passphrase(f"Founder passphrase ({attempt}/{MAX_ATTEMPTS}): ")
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            return False

        if _hash_passphrase(passphrase) == stored_hash:
            print("\nFounder verified. Re-registering on this machine...")
            register_machine(passphrase)
            return True
        else:
            remaining = MAX_ATTEMPTS - attempt
            if remaining > 0:
                print(f"Wrong passphrase. {remaining} attempt(s) remaining.")

    return False


def verify_machine() -> bool:
    """
    Verify Genesis is running on the registered machine.
    Wrong machine → passphrase challenge. Wrong passphrase → exit.
    """
    if not LOCK_FILE.exists():
        register_machine()
        return True

    lock_data = _read_lock()
    if not lock_data:
        print("FATAL: Machine lock file corrupted. Genesis cannot start.")
        sys.exit(1)

    uuid = _get_hardware_uuid()
    if not uuid:
        print("FATAL: Could not read hardware UUID. Genesis cannot start.")
        sys.exit(1)

    # Check if this is the registered machine
    if _hash_uuid(uuid) == lock_data.get("machine_hash", lock_data.get("hash")):
        return True

    # Wrong machine — challenge with passphrase
    if _attempt_passphrase_override(lock_data):
        return True

    print()
    print("=" * 60)
    print("GENESIS — ACCESS DENIED")
    print("This copy of Genesis is not authorized on this hardware.")
    print("Genesis is sovereign software bound to its Founder's machine.")
    print("=" * 60)
    sys.exit(1)


def set_passphrase() -> None:
    """Change the Founder passphrase. Must know the current one."""
    lock_data = _read_lock()
    if not lock_data:
        print("No lock file found. Run verify_machine() first.")
        sys.exit(1)

    stored_hash = lock_data.get("passphrase_hash")
    if stored_hash:
        current = _prompt_passphrase("Current passphrase: ")
        if _hash_passphrase(current) != stored_hash:
            print("Wrong passphrase.")
            sys.exit(1)

    new_pass = _prompt_passphrase("New passphrase: ")
    confirm = _prompt_passphrase("Confirm new passphrase: ")
    if new_pass != confirm:
        print("Passphrases don't match.")
        sys.exit(1)
    if len(new_pass) < 4:
        print("Too short (min 4 characters).")
        sys.exit(1)

    lock_data["passphrase_hash"] = _hash_passphrase(new_pass)
    _write_lock(lock_data)
    _set_passphrase_in_keychain(new_pass)
    print("Passphrase updated.")


if __name__ == "__main__":
    if "--set-pass" in sys.argv:
        set_passphrase()
    else:
        verify_machine()
        print("Machine verified. Genesis is authorized on this hardware.")
