#!/usr/bin/env python3
"""
Prepare NSG upload packages from EEG data.

Scans EEG_DATA_DIR (default: eeg_data/) for .set files. Each .set must have a
matching .fdt (same base name). Creates one zip per .set/.fdt pair in to_upload/,
with params/run.param for AMICA.

Usage:
  python prepare_nsg_upload.py              # Process all .set/.fdt in eeg_data/
  python prepare_nsg_upload.py --files a.set,b.set  # Process specific files only
"""

import mne
import argparse
import shutil
import zipfile
from pathlib import Path

# Default AMICA param values (match .param files); overridable via AMICA_* in .env
PARAM_DEFAULTS = {
    "outdir": "amicaout",
    "max_threads": "2",
    "do_opt_block": "1",
    "blk_min": "256",
    "blk_max": "1024",
    "blk_step": "256",
    "writestep": "50",
    "dble_data": "0",
    "load_rej": "0", "load_A": "0", "load_c": "0", "load_gm": "0",
    "load_alpha": "0", "load_mu": "0", "load_beta": "0", "load_rho": "0",
    "load_comp_list": "0",
    "num_models": "1", "num_mix_comps": "3", "pdftype": "0", "mineig": "1e-15",
    "do_approx_sphere": "1", "share_comps": "0", "share_start": "100",
    "comp_thresh": "0.99", "share_iter": "100", "do_reject": "0",
    "numrej": "5", "rejstart": "1", "rejint": "1", "rejsig": "3.00000",
    "do_newton": "1", "newt_start": "50", "lrate": "0.100000", "max_iter": "2000",
    "do_history": "0", "histstep": "10", "use_grad_norm": "1", "use_min_dll": "1",
    "min_grad_norm": "1.00000e-06", "min_dll": "1.00000e-06", "block_size": "256",
    "fix_init": "0", "print_debug": "0", "num_samples": "1", "field_blocksize": "1",
    "minlrate": "1.00000e-08", "lratefact": "0.500000", "rholrate": "0.050000",
    "rho0": "1.50000", "minrho": "1.00000", "maxrho": "2.00000",
    "rholratefact": "0.500000", "kurt_start": "3", "num_kurt": "5", "kurt_int": "1",
    "newt_ramp": "10", "newtrate": "1.00000", "write_nd": "1", "write_LLt": "1",
    "decwindow": "1", "max_decs": "3",
    "update_A": "1", "update_c": "1", "update_gm": "1", "update_alpha": "1",
    "update_mu": "1", "update_beta": "1", "do_rho": "1",
    "invsigmax": "100.000", "invsigmin": "1.00000e-08", "do_mean": "1",
    "do_sphere": "1", "doPCA": "1", "doscaling": "1", "scalestep": "1",
}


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


def read_set_dims(set_path: Path) -> tuple[int, int, int]:
    """Read EEG .set file and return (data_dim, field_dim, pcakeep)."""
    if not mne:
        raise RuntimeError("mne required: pip install mne")

    # Use MNE's EEGLAB reader, which understands .set/.fdt structure.
    raw = mne.io.read_raw_eeglab(str(set_path), preload=False)

    data_dim = int(raw.info["nchan"])
    # For continuous data, field_dim is number of time points.
    # For epoched data imported as Raw, n_times will still reflect the
    # total samples per channel that AMICA sees.
    field_dim = int(raw.n_times)
    pcakeep = data_dim
    return data_dim, field_dim, pcakeep


def build_param_content(env: dict, fdt_name: str, data_dim: int, field_dim: int, pcakeep: int) -> str:
    """Build full .param file content from env (AMICA_* overrides) and dynamic values."""
    order = [
        "outdir", "max_threads", "do_opt_block", "blk_min", "blk_max", "blk_step",
        "writestep", "dble_data", "load_rej", "load_A", "load_c", "load_gm",
        "load_alpha", "load_mu", "load_beta", "load_rho", "load_comp_list",
        "num_models", "num_mix_comps", "pdftype", "mineig",
        "pcakeep",  # dynamic, injected below
        "do_approx_sphere", "share_comps", "share_start", "comp_thresh", "share_iter",
        "do_reject", "numrej", "rejstart", "rejint", "rejsig",
        "do_newton", "newt_start", "lrate", "max_iter", "do_history", "histstep",
        "use_grad_norm", "use_min_dll", "min_grad_norm", "min_dll", "block_size",
        "fix_init", "print_debug", "num_samples", "field_blocksize",
        "minlrate", "lratefact", "rholrate", "rho0", "minrho", "maxrho", "rholratefact",
        "kurt_start", "num_kurt", "kurt_int", "newt_ramp", "newtrate",
        "write_nd", "write_LLt", "decwindow", "max_decs",
        "update_A", "update_c", "update_gm", "update_alpha", "update_mu", "update_beta",
        "do_rho", "invsigmax", "invsigmin", "do_mean", "do_sphere", "doPCA", "doscaling", "scalestep",
    ]
    lines = [
        f"files {fdt_name}",
        f"outdir {env.get('AMICA_outdir', PARAM_DEFAULTS['outdir'])}",
        f"data_dim {data_dim}",
        f"field_dim {field_dim}",
    ]
    for p in order:
        if p in ("outdir",):
            continue
        if p == "pcakeep":
            lines.append(f"pcakeep {pcakeep}")
            continue
        env_key = f"AMICA_{p}"
        val = env.get(env_key, PARAM_DEFAULTS.get(p, ""))
        lines.append(f"{p} {val}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Prepare NSG upload packages from eeg_data")
    parser.add_argument(
        "--files",
        type=str,
        default=None,
        help="Comma-separated .set filenames to process (default: all in eeg_data/)",
    )
    args = parser.parse_args()

    env = load_env()
    base = Path(__file__).parent
    eeg_data_dir = Path(env.get("EEG_DATA_DIR", "eeg_data"))
    to_upload_dir = Path(env.get("TO_UPLOAD_DIR", "to_upload"))
    param_filename = env.get("PARAM_FILE_PATH", "params/run.param")

    if not eeg_data_dir.is_absolute():
        eeg_data_dir = base / eeg_data_dir
    if not to_upload_dir.is_absolute():
        to_upload_dir = base / to_upload_dir

    eeg_data_dir.mkdir(parents=True, exist_ok=True)
    to_upload_dir.mkdir(parents=True, exist_ok=True)

    if args.files:
        set_names = [s.strip() for s in args.files.split(",") if s.strip()]
        set_paths = [eeg_data_dir / n for n in set_names]
    else:
        set_paths = sorted(eeg_data_dir.glob("*.set"))

    print("=== Preparing NSG Upload Packages ===")
    print(f"EEG data: {eeg_data_dir}")
    print(f"Output: {to_upload_dir}\n")

    created = 0
    for set_path in set_paths:
        if not set_path.exists():
            print(f"Skipping {set_path.name}: not found")
            continue
        base_name = set_path.stem
        fdt_path = set_path.with_suffix(".fdt")
        if not fdt_path.exists():
            print(f"Skipping {base_name}: no matching .fdt")
            continue

        upload_name = base_name
        upload_path = to_upload_dir / upload_name

        print(f"Preparing {base_name}...")
        upload_path.mkdir(parents=True, exist_ok=True)
        shutil.copy2(set_path, upload_path / set_path.name)
        shutil.copy2(fdt_path, upload_path / fdt_path.name)

        try:
            data_dim, field_dim, pcakeep = read_set_dims(set_path)
        except Exception as e:
            print(f"  Warning: could not read .set: {e}. Using defaults (data_dim=64).")
            data_dim = pcakeep = 64
            field_dim = 0

        params_dir = upload_path / "params"
        params_dir.mkdir(exist_ok=True)
        param_path = params_dir / Path(param_filename).name
        param_content = build_param_content(env, fdt_path.name, data_dim, field_dim, pcakeep)
        param_path.write_text(param_content)

        zip_path = to_upload_dir / f"{upload_name}.zip"
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in upload_path.rglob("*"):
                if f.is_file():
                    arcname = f.relative_to(upload_path.parent)
                    zf.write(f, arcname)
        print(f"  Created {upload_name}.zip")
        created += 1

    print(f"\nDone. Created {created} package(s). Run: python upload_nsg_batch.py")


if __name__ == "__main__":
    main()
