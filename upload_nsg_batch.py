#!/usr/bin/env python3
"""
Batch submit AMICA jobs to NSG.

Discovers all .zip files in to_upload/ and submits each with the configured
param file (default: params/run.param).

Usage:
  python upload_nsg_batch.py              # Submit all zips in to_upload/
  python upload_nsg_batch.py --validate   # Validate only
  python upload_nsg_batch.py --zips a.zip,b.zip  # Specific zips only
"""

import argparse
import subprocess
import sys
from pathlib import Path


def load_env():
    """Load .env from script directory."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return {}
    env = {}
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def main():
    parser = argparse.ArgumentParser(description="Batch submit AMICA jobs to NSG")
    parser.add_argument("--validate", action="store_true", help="Validate only, do not submit")
    parser.add_argument(
        "--zips",
        type=str,
        default=None,
        help="Comma-separated zip filenames (default: all in to_upload/)",
    )
    args = parser.parse_args()

    env = load_env()
    base = Path(__file__).parent
    to_upload_dir = env.get("TO_UPLOAD_DIR", "to_upload")
    to_upload = base / to_upload_dir
    param_path = env.get("PARAM_FILE_PATH", "params/run.param")
    upload_script = base / "upload_nsg.py"

    if not upload_script.exists():
        sys.exit(f"Error: {upload_script} not found")
    if not to_upload.exists():
        sys.exit(f"Error: {to_upload} not found. Run prepare_nsg_upload.py first.")

    if args.zips:
        zip_names = [z.strip() for z in args.zips.split(",") if z.strip()]
        zip_paths = [to_upload / n if (to_upload / n).exists() else Path(n) for n in zip_names]
    else:
        zip_paths = sorted(to_upload.glob("*.zip"))

    validate_flag = ["--validate"] if args.validate else []
    action = "Validating" if args.validate else "Submitting"

    submitted = 0
    failed = 0

    for zip_path in zip_paths:
        if not zip_path.exists():
            print(f"  ⏭️  Skipping {zip_path}: not found")
            continue
        zip_name = zip_path.name
        label = zip_path.stem
        # Param path relative to extracted zip root (workspace); NSG extracts so root = basename/
        param_in_zip = param_path
        print(f"\n{action} {label} ({zip_name})...")
        cmd = [
            sys.executable,
            str(upload_script),
            zip_name,
            "--param",
            param_in_zip,
            *validate_flag,
        ]
        try:
            result = subprocess.run(cmd, cwd=str(base), check=False)
            if result.returncode == 0:
                submitted += 1
            else:
                failed += 1
                print(f"  ❌ Failed (exit {result.returncode})")
        except Exception as e:
            print(f"  ❌ Error: {e}")
            failed += 1

    print("\n" + "=" * 50)
    print(f"Done. Submitted: {submitted}, Failed: {failed}")
    if not args.validate and submitted > 0:
        print("View jobs: python nsg_dashboard.py")


if __name__ == "__main__":
    main()
