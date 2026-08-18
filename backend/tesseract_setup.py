"""Checks for the Tesseract OCR engine at startup and tries to install it
automatically on Linux/macOS. On Windows, silent install isn't possible,
so this prints manual instructions instead.
"""

import platform
import shutil
import subprocess
import sys


def _tesseract_found() -> bool:
    try:
        result = subprocess.run(
            ["tesseract", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0
    except (FileNotFoundError, OSError):
        return False


def _is_wsl() -> bool:
    try:
        with open("/proc/version", "r") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


def _install_debian() -> bool:
    print("Tesseract not found. Attempting to install via apt-get ...")
    try:
        subprocess.run(["sudo", "apt-get", "update"], check=True)
        subprocess.run(
            ["sudo", "apt-get", "install", "-y", "tesseract-ocr"], check=True
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"Automatic install via apt-get failed: {exc}")
        return False


def _install_macos() -> bool:
    if not shutil.which("brew"):
        print("Homebrew not found; can't auto-install Tesseract.")
        return False
    print("Tesseract not found. Attempting to install via Homebrew ...")
    try:
        subprocess.run(["brew", "install", "tesseract"], check=True)
        return True
    except subprocess.CalledProcessError as exc:
        print(f"Automatic install via brew failed: {exc}")
        return False


def _print_windows_instructions() -> None:
    print(
        "\n"
        "Tesseract OCR was not found on this system.\n"
        "Windows installers can't be applied silently, so please install it manually:\n"
        "\n"
        "  1. Download the installer from the official Tesseract releases page:\n"
        "     https://github.com/UB-Mannheim/tesseract/wiki\n"
        "  2. Run the installer (default install path is usually fine).\n"
        "  3. Either add the install folder (e.g. C:\\Program Files\\Tesseract-OCR)\n"
        "     to your PATH, or set the TESSERACT_CMD environment variable to the\n"
        "     full path of tesseract.exe, e.g.:\n"
        "       set TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n"
        "  4. Re-run this app.\n"
    )


def _print_manual_instructions() -> None:
    print(
        "\n"
        "Could not automatically install Tesseract OCR.\n"
        "Please install it manually for your system and re-run this app:\n"
        "  Debian/Ubuntu/WSL: sudo apt-get update && sudo apt-get install -y tesseract-ocr\n"
        "  macOS:             brew install tesseract\n"
        "  Windows:            https://github.com/UB-Mannheim/tesseract/wiki\n"
    )


def ensure_tesseract_installed() -> bool:
    """Ensure Tesseract is available, attempting auto-install if possible.

    Returns True if Tesseract is (now) available, False otherwise.
    Callers should treat False as fatal for OCR-related requests, but
    the web server can still start so the frontend can show a clear
    error rather than crashing outright.
    """
    if _tesseract_found():
        print("Tesseract OCR found.")
        return True

    system = platform.system()

    if system == "Linux" or _is_wsl():
        installed = _install_debian()
    elif system == "Darwin":
        installed = _install_macos()
    elif system == "Windows":
        _print_windows_instructions()
        return False
    else:
        installed = False

    if installed and _tesseract_found():
        print("Tesseract OCR installed successfully.")
        return True

    _print_manual_instructions()
    return False


if __name__ == "__main__":
    ok = ensure_tesseract_installed()
    sys.exit(0 if ok else 1)
