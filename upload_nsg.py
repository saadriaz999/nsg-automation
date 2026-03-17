#!/usr/bin/env python3
"""
Submit AMICA jobs to NSG (Neuroscience Gateway).

Loads credentials and AMICA job params from .env in the same directory.
Usage:
  python upload_nsg.py <zip_file> --param <param_file> [--validate]
  python upload_nsg.py upload_33.zip --param params/important.param
  python upload_nsg.py upload_30.zip --param params/unimportant.param
"""

import argparse
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("Install requests: pip install requests")
    sys.exit(1)


def load_env():
    """Load .env file from script directory."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        sys.exit(f"Error: {env_path} not found. Create it from .env.example")
    env = {}
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def submit_job(zip_path: Path, param_file: str, validate: bool, env: dict, client_job_id: str = None) -> None:
    """Submit a single AMICA job to NSG."""
    url_base = env["URL"].rstrip("/")
    user = env["NSGR_USER"]
    job_url = f"{url_base}/job/{user}"
    if validate:
        job_url += "/validate"

    if not zip_path.exists():
        sys.exit(f"Error: zip file not found: {zip_path}")

    # AMICA job params from .env (with defaults)
    data = {
        "metadata.statusEmail": env.get("NSG_STATUS_EMAIL", "true"),
        "tool": env.get("NSG_TOOL", "AMICA_EXPANSE"),
        "vparam.filename_": param_file,
        "vparam.number_cores_": env.get("AMICA_NUMBER_CORES", "8"),
        "vparam.number_gbmemorypernode_": env.get("AMICA_GBMEMORYPERNODE", "64"),
        "vparam.number_nodes_": env.get("AMICA_NUMBER_NODES", "1"),
        "vparam.runtime_": env.get("AMICA_RUNTIME_HOURS", "1"),
        "vparam.tasks_per_node_": env.get("AMICA_TASKS_PER_NODE", "1"),
        "vparam.threads_per_task_": env.get("AMICA_THREADS_PER_TASK", "8"),
    }
    if client_job_id:
        data["metadata.clientJobId"] = client_job_id

    files = {"input.infile_": open(zip_path, "rb")}
    try:
        r = requests.post(
            job_url,
            auth=(env["NSGR_USER"], env["PASSWORD"]),
            headers={"cipres-appkey": env["KEY"]},
            files=files,
            data=data,
            timeout=300,
        )
        files["input.infile_"].close()

        print(f"Status: {r.status_code}")
        print(r.text[:2000] if r.text else "(no body)")
        if r.status_code not in (200, 201):
            sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Submit AMICA job to NSG")
    parser.add_argument("zip_file", help="Zip file to upload (e.g. upload_33.zip)")
    parser.add_argument("--validate", action="store_true", help="Validate only, do not submit")
    parser.add_argument(
        "--param",
        required=True,
        help="Param file path inside zip (e.g. params/important.param or params/unimportant.param)",
    )
    args = parser.parse_args()

    env = load_env()
    for k in ("NSGR_USER", "PASSWORD", "KEY", "URL"):
        if k not in env or not env[k]:
            sys.exit(f"Error: {k} not set in .env")

    base = Path(__file__).parent
    to_upload = base / env.get("TO_UPLOAD_DIR", "to_upload")
    zip_path = Path(args.zip_file)
    if not zip_path.is_absolute():
        zip_path = to_upload / zip_path

    zip_stem = zip_path.stem
    client_job_id = zip_stem if not args.validate else None

    action = "Validating" if args.validate else "Submitting"
    print(f"{action} {zip_path} with {args.param}...")
    submit_job(zip_path, args.param, args.validate, env, client_job_id)
    print("Done.")


if __name__ == "__main__":
    main()
