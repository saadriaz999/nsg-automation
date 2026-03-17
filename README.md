# NSG Automation

A Python toolkit for using the **Neuroscience Gateway (NSG)** portal programmatically: prepare upload packages from any EEG data, submit AMICA jobs, and monitor them via a web dashboard.

## Overview

1. `**prepare_nsg_upload.py`** — Scan `eeg_data/` for .set/.fdt pairs, create param files, and zip them for NSG
2. `**upload_nsg.py`** — Submit a single AMICA job to NSG
3. `**upload_nsg_batch.py**` — Batch submit all zips in `to_upload/`
4. `**nsg_dashboard.py**` — Flask web app to view job status and download results

## Setup

### 1. Python version

Requires **Python 3.8+**.

```bash
python3 --version
```

### 2. Create a virtual environment

From the project root (`nsg_automation/`):

```bash
python3 -m venv venv
```

This creates a `venv/` folder containing an isolated Python environment.

### 3. Activate the virtual environment

**You must activate the venv whenever you open a new terminal** — activation does not persist across terminals.

**macOS / Linux:**

```bash
source venv/bin/activate
```

**Windows (Command Prompt):**

```cmd
venv\Scripts\activate.bat
```

**Windows (PowerShell):**

```powershell
venv\Scripts\Activate.ps1
```

You should see `(venv)` in your prompt when active.

### 4. Install dependencies

With the venv activated:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure environment variables

Copy the example config and edit it with your credentials in the newly created .env file:

```bash
cp .env.example .env
```

Edit `.env` and set:


| Variable    | What to put                                                                              |
| ----------- | ---------------------------------------------------------------------------------------- |
| `NSGR_USER` | Your NSG username                                                                        |
| `PASSWORD`  | Your NSG password                                                                        |
| `KEY`       | Your CIPRES application key (see below)                                                  |
| `URL`       | CIPRES REST API URL (typically `https://nsgr.sdsc.edu:8443/cipresrest/v1`) (already set) |

**How to get the CIPRES application key:**

1. Log in to the [NSG portal](https://nsgr.sdsc.edu:8443/restusers) with your NSG credentials.
2. In the top menu, open **Developer** → **Application Management** (or **My Profile**).
3. If needed, **Register a new application**. Fill in the form (name, description).
4. After registration, you receive an **Application ID** (e.g. `myapp-XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX`). This is your `KEY`.
5. Put that value in `.env` as `KEY=...`.

Paths (`EEG_DATA_DIR`, `TO_UPLOAD_DIR`, `PARAM_FILE_PATH`) have defaults; adjust them if needed.

**Do not commit `.env`** — it contains secrets. The repo’s `.gitignore` should exclude it.

### 6. Add EEG data

Place your `.set` and `.fdt` file pairs in `eeg_data/` (or the directory set by `EEG_DATA_DIR`).

---

**Quick setup summary:**

```bash
cd nsg_automation
python3 -m venv venv
source venv/bin/activate          # macOS/Linux
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your NSGR_USER, PASSWORD, KEY
```

## Usage

### 1. Add EEG data

Place your EEG files in `eeg_data/`. Each `.set` file must have a matching `.fdt` with the same base name:

```
eeg_data/
├── subject01.set
├── subject01.fdt
├── H1004_subset_48important.set
├── H1004_subset_48important.fdt
└── ...
```

### 2. Prepare upload packages

```bash
python prepare_nsg_upload.py
# Or specific files:
python prepare_nsg_upload.py --files subject01.set,subject02.set
```

Creates `to_upload/<basename>.zip` for each .set/.fdt pair, with `params/run.param` for AMICA. `data_dim`, `field_dim`, and `pcakeep` are read from the .set file via scipy.

### 3. Submit jobs

```bash
# Single job
python upload_nsg.py subject01.zip --param subject01/params/run.param

# Batch (all zips in to_upload/)
python upload_nsg_batch.py
python upload_nsg_batch.py --validate   # Validate only
python upload_nsg_batch.py --zips a.zip,b.zip   # Specific zips
```

### 4. View results

```bash
python nsg_dashboard.py
```

Open [http://localhost:5001](http://localhost:5001).

## Configuration (.env)

### Paths


| Variable          | Default          | Description                     |
| ----------------- | ---------------- | ------------------------------- |
| `EEG_DATA_DIR`    | eeg_data         | Folder with .set/.fdt files     |
| `TO_UPLOAD_DIR`   | to_upload        | Output folder for zips          |
| `PARAM_FILE_PATH` | params/run.param | Param file path inside each zip |


### NSG credentials


| Variable    | Description                                                                                                 |
| ----------- | ----------------------------------------------------------------------------------------------------------- |
| `NSGR_USER` | NSG username                                                                                                |
| `PASSWORD`  | NSG password                                                                                                |
| `KEY`       | CIPRES app key                                                                                              |
| `URL`       | CIPRES REST API (e.g. [https://nsgr.sdsc.edu:8443/cipresrest/v1](https://nsgr.sdsc.edu:8443/cipresrest/v1)) |


### AMICA job params (NSG resources)


| Variable                 | Default |
| ------------------------ | ------- |
| `AMICA_NUMBER_NODES`     | 1       |
| `AMICA_NUMBER_CORES`     | 8       |
| `AMICA_GBMEMORYPERNODE`  | 64      |
| `AMICA_RUNTIME_HOURS`    | 1       |
| `AMICA_TASKS_PER_NODE`   | 1       |
| `AMICA_THREADS_PER_TASK` | 8       |


### AMICA .param overrides

All parameters from .param files can be overridden in `.env` with the `AMICA`_ prefix. See `.env.example` for the full list (e.g. `AMICA_max_iter`, `AMICA_num_mix_comps`, `AMICA_lrate`).

## File layout

```
nsg_automation/
├── eeg_data/              # Your .set and .fdt files
├── to_upload/             # Created zips (after prepare)
├── prepare_nsg_upload.py
├── upload_nsg.py
├── upload_nsg_batch.py
├── nsg_dashboard.py
├── templates/
│   └── dashboard.html
├── requirements.txt
├── .env
└── .env.example
```

