#!/usr/bin/env python3
"""
apk_cloner.py - Utilitas CLI untuk mengubah package name (clone) file APK
sehingga dua versi aplikasi dapat terpasang berdampingan di Android.

Kebutuhan sistem:
  - Python 3.8+
  - apktool
  - zipalign   (dari Android SDK Build-Tools)
  - apksigner  (dari Android SDK Build-Tools)
  - keytool    (dari JDK, hanya diperlukan jika keystore belum tersedia)

Contoh penggunaan:
  python3 apk_cloner.py app.apk
  python3 apk_cloner.py app.apk --suffix .alt --label "My App (Alt)"
  python3 apk_cloner.py app.apk --new-package com.example.myapp.staging -o staging.apk
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)

ATTR_NAME = f"{{{ANDROID_NS}}}name"
ATTR_LABEL = f"{{{ANDROID_NS}}}label"
ATTR_AUTHORITIES = f"{{{ANDROID_NS}}}authorities"
ATTR_PERMISSION = f"{{{ANDROID_NS}}}permission"
ATTR_READ_PERMISSION = f"{{{ANDROID_NS}}}readPermission"
ATTR_WRITE_PERMISSION = f"{{{ANDROID_NS}}}writePermission"
ATTR_TASK_AFFINITY = f"{{{ANDROID_NS}}}taskAffinity"


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        sys.exit(
            f"[ERROR] Tool '{name}' tidak ditemukan di PATH. "
            f"Pastikan apktool, Android build-tools (zipalign, apksigner), dan JDK sudah terpasang."
        )
    return path


def run_cmd(cmd: list[str], step: str) -> None:
    print(f"[*] {step}...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        if result.stdout.strip():
            print(result.stdout.strip(), file=sys.stderr)
        if result.stderr.strip():
            print(result.stderr.strip(), file=sys.stderr)
        sys.exit(f"[ERROR] Gagal pada tahap: {step}")


def validate_package_name(pkg: str) -> None:
    pattern = r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$"
    if not re.match(pattern, pkg):
        sys.exit(
            f"[ERROR] Format package name tidak valid: '{pkg}'. "
            "Gunakan huruf/angka/underscore yang dipisahkan titik (misal: com.contoh.app.alt)."
        )


def replace_pkg_prefix(value: str, old_pkg: str, new_pkg: str) -> str:
    if value == old_pkg:
        return new_pkg
    if value.startswith(old_pkg + ".") or value.startswith(old_pkg + ":"):
        return new_pkg + value[len(old_pkg):]
    return value


def ensure_keystore(keystore: Path, store_pass: str, alias: str, key_pass: str) -> None:
    if keystore.exists():
        return
    require_tool("keytool")
    keystore.parent.mkdir(parents=True, exist_ok=True)
    run_cmd(
        [
            "keytool",
            "-genkeypair",
            "-v",
            "-keystore",
            str(keystore),
            "-storepass",
            store_pass,
            "-alias",
            alias,
            "-keypass",
            key_pass,
            "-keyalg",
            "RSA",
            "-keysize",
            "2048",
            "-validity",
            "10000",
            "-dname",
            "CN=Local Clone, OU=Dev, O=Local, L=ID, S=ID, C=ID",
        ],
        f"Membuat keystore baru di {keystore}",
    )


def patch_manifest(
    manifest_path: Path,
    suffix: str,
    new_package: str | None,
    new_label: str | None,
) -> tuple[str, str]:
    tree = ET.parse(manifest_path)
    root = tree.getroot()

    old_pkg = root.get("package")
    if not old_pkg:
        sys.exit("[ERROR] Atribut 'package' tidak ditemukan di AndroidManifest.xml.")

    target_pkg = new_package if new_package else f"{old_pkg}{suffix}"
    validate_package_name(target_pkg)

    if target_pkg == old_pkg:
        sys.exit("[ERROR] Package name baru sama dengan package name lama.")

    root.set("package", target_pkg)
    print(f"    Package: {old_pkg} -> {target_pkg}")

    changed_authorities = 0
    changed_perms = 0

    for elem in root.iter():
        tag = elem.tag

        # Ubah android:authorities agar tidak bentrok dengan aplikasi asli
        authorities = elem.get(ATTR_AUTHORITIES)
        if authorities:
            parts = [
                replace_pkg_prefix(part.strip(), old_pkg, target_pkg)
                for part in authorities.split(";")
            ]
            updated = ";".join(parts)
            if updated != authorities:
                elem.set(ATTR_AUTHORITIES, updated)
                changed_authorities += 1

        # Ubah custom permission yang memakai prefix package name lama
        if tag in {"permission", "permission-group", "uses-permission"}:
            perm_name = elem.get(ATTR_NAME)
            if perm_name and (perm_name == old_pkg or perm_name.startswith(old_pkg + ".")):
                elem.set(ATTR_NAME, replace_pkg_prefix(perm_name, old_pkg, target_pkg))
                changed_perms += 1

        for perm_attr in (ATTR_PERMISSION, ATTR_READ_PERMISSION, ATTR_WRITE_PERMISSION):
            val = elem.get(perm_attr)
            if val and (val == old_pkg or val.startswith(old_pkg + ".")):
                elem.set(perm_attr, replace_pkg_prefix(val, old_pkg, target_pkg))
                changed_perms += 1

        # Ubah taskAffinity kustom jika mengarah ke package name lama
        affinity = elem.get(ATTR_TASK_AFFINITY)
        if affinity and (affinity == old_pkg or affinity.startswith(old_pkg + ".")):
            elem.set(ATTR_TASK_AFFINITY, replace_pkg_prefix(affinity, old_pkg, target_pkg))

        # Pastikan class name komponen di <application> tidak kehilangan prefix package asli
        if tag in {"application", "activity", "activity-alias", "service", "receiver", "provider"}:
            comp_name = elem.get(ATTR_NAME)
            if comp_name:
                if comp_name.startswith("."):
                    elem.set(ATTR_NAME, old_pkg + comp_name)
                elif "." not in comp_name:
                    elem.set(ATTR_NAME, f"{old_pkg}.{comp_name}")

        if tag == "application" and new_label:
            elem.set(ATTR_LABEL, new_label)
            print(f"    Label  : {new_label}")

    print(f"    Updated: {changed_authorities} provider authorities, {changed_perms} permission refs")

    tree.write(manifest_path, encoding="utf-8", xml_declaration=True)
    return old_pkg, target_pkg


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ubah package name (clone), zipalign, dan re-sign file APK."
    )
    parser.add_argument("input_apk", help="Path ke file APK sumber.")
    parser.add_argument(
        "-o",
        "--output",
        help="Path file APK hasil (default: <nama>_cloned_signed.apk).",
    )
    parser.add_argument(
        "--suffix",
        default=".alt",
        help="Akhiran untuk package name baru (default: .alt).",
    )
    parser.add_argument(
        "--new-package",
        help="Tentukan package name baru secara penuh (menimpa --suffix).",
    )
    parser.add_argument(
        "--label",
        help="Ubah nama tampilan aplikasi di launcher (opsional).",
    )
    parser.add_argument(
        "--keystore",
        default=str(Path.home() / ".apk_cloner" / "debug.jks"),
        help="Path keystore untuk menandatangani APK (dibuat otomatis jika belum ada).",
    )
    parser.add_argument(
        "--ks-pass",
        default="android",
        help="Password keystore (default: android).",
    )
    parser.add_argument(
        "--key-pass",
        default="android",
        help="Password key alias (default: android).",
    )
    parser.add_argument(
        "--alias",
        default="clonekey",
        help="Alias key di dalam keystore (default: clonekey).",
    )
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help="Simpan folder sementara hasil decompile untuk debugging.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_apk = Path(args.input_apk).expanduser().resolve()
    if not input_apk.is_file():
        sys.exit(f"[ERROR] File APK tidak ditemukan: {input_apk}")

    if args.output:
        output_apk = Path(args.output).expanduser().resolve()
    else:
        output_apk = input_apk.with_name(f"{input_apk.stem}_cloned_signed.apk")

    require_tool("apktool")
    require_tool("zipalign")
    require_tool("apksigner")

    keystore = Path(args.keystore).expanduser().resolve()
    ensure_keystore(keystore, args.ks_pass, args.alias, args.key_pass)

    tmp_dir = Path(tempfile.mkdtemp(prefix="apk_cloner_"))
    decoded_dir = tmp_dir / "decoded"
    rebuilt_apk = tmp_dir / "rebuilt.apk"
    aligned_apk = tmp_dir / "aligned.apk"

    try:
        # 1. Decompile resource & manifest (DEX dibiarkan utuh dengan -s agar cepat dan minim error)
        run_cmd(
            ["apktool", "d", "-f", "-s", str(input_apk), "-o", str(decoded_dir)],
            "Mendekode AndroidManifest.xml dan resource APK",
        )

        # 2. Modifikasi AndroidManifest.xml
        manifest_path = decoded_dir / "AndroidManifest.xml"
        if not manifest_path.is_file():
            sys.exit("[ERROR] AndroidManifest.xml tidak ditemukan setelah decompile.")
        print("[*] Memperbarui AndroidManifest.xml...")
        old_pkg, new_pkg = patch_manifest(
            manifest_path,
            suffix=args.suffix,
            new_package=args.new_package,
            new_label=args.label,
        )

        # 3. Rebuild APK
        run_cmd(
            ["apktool", "b", str(decoded_dir), "-o", str(rebuilt_apk)],
            "Membangun ulang file APK",
        )

        # 4. Zipalign
        run_cmd(
            ["zipalign", "-f", "-p", "4", str(rebuilt_apk), str(aligned_apk)],
            "Melakukan zipalign pada APK",
        )

        # 5. Sign APK (APK Signature Scheme v1/v2/v3)
        output_apk.parent.mkdir(parents=True, exist_ok=True)
        run_cmd(
            [
                "apksigner",
                "sign",
                "--ks",
                str(keystore),
                "--ks-key-alias",
                args.alias,
                "--ks-pass",
                f"pass:{args.ks_pass}",
                "--key-pass",
                f"pass:{args.key_pass}",
                "--out",
                str(output_apk),
                str(aligned_apk),
            ],
            "Menandatangani ulang APK dengan apksigner",
        )

        # 6. Verifikasi signature
        run_cmd(
            ["apksigner", "verify", str(output_apk)],
            "Memverifikasi signature APK hasil",
        )

        print("\n[SELESAI]")
        print(f"  Package lama : {old_pkg}")
        print(f"  Package baru : {new_pkg}")
        print(f"  Output APK   : {output_apk}")
    finally:
        if args.keep_temp:
            print(f"[*] Folder sementara disimpan di: {tmp_dir}")
        else:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
