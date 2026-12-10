"""Measure semantic tool, browser and font inputs for one resumable execution.

Process identifiers, timestamps, temporary directories and cache locations do
not identify a rendering environment. The selected browser distributions and
explicit library overrides are content-bound instead; each engine also passes
the existing strict live version and Japanese font-face checks.
"""

from importlib.metadata import distribution, version
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from browser_env import browser_session
from frozen_acceptance_resume import fingerprint, require
from reproduce_rc28 import digest


def directory_fingerprint(directory):
    """Bind package bytes, following regular-file symlinks without walking links."""
    directory = Path(directory).resolve(strict=True)
    require(directory.is_dir(), "Tool distribution directory is missing")
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_dir():
            require(not path.is_symlink(), "Linked tool subdirectories require an explicit resolved distribution")
            continue
        require(path.resolve(strict=True).is_file(), "Tool distribution contains a non-file")
        files[path.relative_to(directory).as_posix()] = digest(path)
    require(files, "Tool distribution is empty")
    return {"files": len(files), "filesSHA256": fingerprint(files)}


def package_fingerprint(name):
    package = distribution(name)
    files = {}
    for item in package.files or ():
        # Interpreter cache is neither distributed source nor an execution input.
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        path = Path(package.locate_file(item))
        require(path.is_file(), "Python package input is missing: " + str(item))
        files[str(item)] = digest(path)
    require(files, "Python package distribution inventory is missing: " + name)
    return {"version": version(name), "files": len(files), "filesSHA256": fingerprint(files)}


def execution_environment():
    timeout = os.environ.get("ZUGUMI_BROWSER_TIMEOUT_MS", "30000")
    require(timeout.isdecimal() and int(timeout) > 0, "Browser timeout must be a positive integer")
    binaries = {}
    for name in ("bun", "fc-match"):
        path = shutil.which(name)
        require(path is not None, "Required acceptance tool is missing: " + name)
        command = [path, "--version"]
        result = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT).strip()
        binaries[name] = {"version": result, "sha256": digest(Path(path).resolve(strict=True))}
    browsers = {}
    for engine in ("chromium", "webkit"):
        with browser_session(strict=True, engine=engine) as (context, metadata, _network):
            executable = os.environ.get("ZUGUMI_" + engine.upper()) or context.browser.browser_type.executable_path
            path = Path(executable).resolve(strict=True)
            browsers[engine] = {"metadata": metadata, "executableSHA256": digest(path),
                                "distribution": directory_fingerprint(path.parent)}
    library_directories = [Path(item) for item in os.environ.get("LD_LIBRARY_PATH", "").split(":") if item]
    # Preserve order: dynamic linking chooses the first matching library.
    libraries = [directory_fingerprint(path) for path in library_directories]
    settings = {name: os.environ.get(name) for name in (
        "LANG", "LC_ALL", "LC_CTYPE", "TZ", "FONTCONFIG_FILE", "FONTCONFIG_PATH",
        "WEBKIT_FORCE_COMPLEX_TEXT", "WEBKIT_DISABLE_COMPOSITING_MODE", "LIBGL_ALWAYS_SOFTWARE",
        "GDK_BACKEND", "DISPLAY", "WAYLAND_DISPLAY", "PYTHONHASHSEED", "PYTHONPATH",
        "NODE_OPTIONS", "BUN_OPTIONS", "LD_PRELOAD", "LD_AUDIT",
    )}
    return {
        "schemaVersion": 1, "platform": {"system": platform.system(), "machine": platform.machine(), "libc": list(platform.libc_ver())},
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "executableSHA256": digest(Path(sys.executable).resolve(strict=True))},
        "packages": {name: package_fingerprint(name) for name in ("playwright", "Pillow")},
        "tools": binaries, "browsers": browsers, "libraryOverrides": libraries,
        "browserTimeoutMs": int(timeout), "settings": settings,
    }
