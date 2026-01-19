#!/usr/bin/env python

import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

# Updates py/requirements.txt with latest compatible versions using pip
# Run with: bazel run //scripts:update_py_deps


def main():
    script_dir = Path(__file__).resolve().parent
    requirements_file = script_dir.parent / "py" / "requirements.txt"

    if not requirements_file.exists():
        print(f"Error: {requirements_file} not found")
        sys.exit(1)

    print(f"Checking {requirements_file}")

    # Parse current requirements preserving original format
    current_lines = requirements_file.read_text().split("\n")
    # Remove trailing empty line from final newline if present
    if current_lines and current_lines[-1] == "":
        current_lines = current_lines[:-1]

    packages = []  # (original_line, package_name_with_extras, package_name_normalized)
    for line in current_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "==" in stripped:
            name_with_extras, version = stripped.split("==", 1)
            # Normalize: remove extras for pip queries
            name_normalized = name_with_extras.split("[")[0].lower()
            packages.append((line, name_with_extras, name_normalized))

    if not packages:
        print("No packages found in requirements file")
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmpdir:
        venv_dir = Path(tmpdir) / "venv"

        # Create virtual environment
        print("Creating temporary virtual environment...")
        subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            check=True,
            capture_output=True,
        )

        # Cross-platform pip path: Scripts on Windows, bin on Unix
        if platform.system() == "Windows":
            pip = venv_dir / "Scripts" / "pip.exe"
        else:
            pip = venv_dir / "bin" / "pip"

        # Upgrade pip first
        subprocess.run(
            [str(pip), "install", "-q", "--upgrade", "pip"],
            check=True,
            capture_output=True,
        )

        # Install packages (with extras) to let pip resolve versions
        install_names = [p[1] for p in packages]  # name_with_extras
        print(f"Installing {len(install_names)} packages...")
        result = subprocess.run(
            [str(pip), "install", "-q"] + install_names,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"Error installing packages:\n{result.stderr}")
            sys.exit(1)

        # Get installed versions
        result = subprocess.run(
            [str(pip), "list", "--format=json"],
            capture_output=True,
            text=True,
            check=True,
        )
        installed = {
            pkg["name"].lower(): pkg["version"] for pkg in json.loads(result.stdout)
        }

        # Update versions in original lines
        updated_lines = []
        updates = []
        for orig_line, name_with_extras, name_normalized in packages:
            stripped = orig_line.strip()
            old_version = stripped.split("==")[1]
            new_version = installed.get(name_normalized)

            if new_version is None:
                print(f"  Warning: {name_with_extras} not found in installed packages")
                updated_lines.append(stripped)
            elif new_version != old_version:
                updates.append((name_with_extras, old_version, new_version))
                updated_lines.append(f"{name_with_extras}=={new_version}")
                print(f"  {name_with_extras}: {old_version} -> {new_version}")
            else:
                updated_lines.append(stripped)

        if not updates:
            print("\nAll packages are up to date!")
            return

        # Rebuild file preserving non-package lines
        new_content = []
        pkg_idx = 0
        for line in current_lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "==" in stripped:
                new_content.append(updated_lines[pkg_idx])
                pkg_idx += 1
            else:
                new_content.append(line)

        requirements_file.write_text("\n".join(new_content) + "\n")
        print(f"\nUpdated {len(updates)} package(s)")


if __name__ == "__main__":
    main()
