#!/usr/bin/env python3
"""
Flask dashboard for NSG (CIPRES) jobs.
Shows name, id, time, status, file size, and download buttons.
Run: python nsg_dashboard.py
"""

import re
import datetime
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlparse

from flask import Flask, Response, render_template
import requests

app = Flask(__name__)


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


def nsg_get(path: str, env: dict, base_url: str = None):
    """GET from NSG API with auth."""
    base = (base_url or env["URL"]).rstrip("/")
    url = f"{base}{path}" if path.startswith("/") else f"{base}/{path}"
    r = requests.get(
        url,
        auth=(env["NSGR_USER"], env["PASSWORD"]),
        headers={"cipres-appkey": env["KEY"]},
        timeout=60,
    )
    r.raise_for_status()
    return r.text


def nsg_get_stream(path: str, env: dict, base_url: str = None):
    """GET from NSG API, streaming (for downloads)."""
    base = (base_url or env["URL"]).rstrip("/")
    url = f"{base}{path}" if path.startswith("/") else f"{base}/{path}"
    r = requests.get(
        url,
        auth=(env["NSGR_USER"], env["PASSWORD"]),
        headers={"cipres-appkey": env["KEY"]},
        stream=True,
        timeout=120,
    )
    r.raise_for_status()
    return r


def _text(elem):
    if elem is None:
        return ""
    return (elem.text or "").strip()


def _find(elem, *tags):
    if elem is None:
        return None
    for tag in tags:
        found = elem.find(tag)
        if found is not None:
            return found
        tag_lower = tag.lower()
        for e in elem.iter():
            if _local_tag(e.tag).lower() == tag_lower:
                return e
    return None


def _find_url(elem):
    if elem is None:
        return None
    url_elem = _find(elem, "url")
    if url_elem is not None and url_elem.text:
        return url_elem.text.strip()
    for child in elem:
        if "url" in (child.tag or "").lower() or child.tag == "url":
            if child.text:
                return child.text.strip()
    return None


def _local_tag(tag):
    if not tag:
        return ""
    return tag.split("}")[-1] if "}" in tag else tag


def _find_all(elem, tag):
    if elem is None:
        return []
    return [e for e in elem.iter() if _local_tag(e.tag) == tag]


def parse_job_list(xml_text: str):
    """Parse CIPRES job list XML. Returns list of dicts."""
    jobs = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return jobs

    job_elems = _find_all(root, "jobstatus")
    if not job_elems:
        if root.tag and "jobstatus" in (root.tag or ""):
            job_elems = [root]
        else:
            job_elems = list(root)

    for je in job_elems:
        if je is None:
            continue
        job_handle = _text(_find(je, "jobHandle")) or _text(je)
        if not job_handle or "JOB" not in job_handle.upper():
            continue

        client_id = ""
        meta = _find(je, "metadata")
        if meta is not None:
            for entry in _find_all(meta, "entry"):
                key_elem = _find(entry, "key")
                if key_elem is not None and _text(key_elem).lower() == "clientjobid":
                    val_elem = _find(entry, "value")
                    client_id = _text(val_elem) if val_elem is not None else ""
                    break
        if not client_id:
            for elem in je.iter():
                if elem is not je and _local_tag(elem.tag).lower() == "clientjobid":
                    client_id = _text(elem) or (elem.get("value") if hasattr(elem, "get") else "")
                    break

        job_stage = _text(_find(je, "jobStage")) or "UNKNOWN"
        terminal = _text(_find(je, "terminalStage")).lower() == "true"
        failed = _text(_find(je, "failed")).lower() == "true"

        submitted = _text(_find(je, "dateSubmitted"))
        if not submitted:
            for m in _find_all(je, "message"):
                ts = _find(m, "timestamp")
                if ts is not None and ts.text:
                    submitted = ts.text.strip()
                    break

        results_uri_elem = _find(je, "resultsUri")
        results_url = _find_url(results_uri_elem) if results_uri_elem else None
        self_uri_elem = _find(je, "selfUri")
        self_url = _find_url(self_uri_elem) if self_uri_elem else None

        jobs.append({
            "job_handle": job_handle,
            "name": client_id if client_id else None,
            "self_url": self_url,
            "status": "FAILED" if failed else ("COMPLETED" if terminal else job_stage),
            "submitted": submitted,
            "results_url": results_url,
            "terminal": terminal,
        })
    return jobs


def parse_results_list(response_text: str, base_url: str):
    """Parse CIPRES results. Returns list of {name, size, download_url, doc_id}."""
    files = []
    text = response_text.strip()

    if text.startswith("{"):
        try:
            import json
            data = json.loads(text)
            items = data.get("jobfiles", data.get("jobfile", data.get("files", data.get("file", []))))
            if not isinstance(items, list):
                items = [items] if items else []
            for it in items:
                if isinstance(it, dict):
                    doc_id = str(it.get("docId", it.get("docid", "")))
                    if not doc_id and it.get("downloadUri"):
                        u = it["downloadUri"].get("url", it["downloadUri"]) if isinstance(it["downloadUri"], dict) else it["downloadUri"]
                        doc_id = str(u).rstrip("/").split("/")[-1].split("?")[0]
                    if doc_id:
                        name = it.get("name", it.get("filename", "output"))
                        size = int(it.get("length", it.get("size", 0)) or 0)
                        files.append({
                            "name": name or "output",
                            "name_raw": name or "output",
                            "size": size,
                            "size_str": format_size(size),
                            "download_url": f"{base_url.rstrip('/')}/output/{doc_id}",
                            "doc_id": doc_id,
                        })
            return files
        except (json.JSONDecodeError, KeyError):
            pass

    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return files

    job_files = _find_all(root, "jobfile") or _find_all(root, "jobFile") or _find_all(root, "file")

    for jf in job_files:
        name = _text(_find(jf, "name")) or _text(_find(jf, "filename"))
        length = _text(_find(jf, "length")) or _text(_find(jf, "size"))
        try:
            size = int(length) if length else 0
        except ValueError:
            size = 0

        download_uri = _find(jf, "downloadUri")
        url = _find_url(download_uri) if download_uri else None

        doc_id = _text(_find(jf, "docId")) or _text(_find(jf, "docid"))
        if not doc_id and url:
            doc_id = url.rstrip("/").split("/")[-1].split("?")[0]
        if not doc_id:
            continue

        if not url:
            url = f"{base_url.rstrip('/')}/output/{doc_id}"
        rel = _text(_find(jf, "rel"))
        title = _text(_find(jf, "title"))
        label = name or title or rel or "output"
        files.append({
            "name": label,
            "name_raw": name or "output",
            "size": size,
            "size_str": format_size(size),
            "download_url": url,
            "doc_id": doc_id,
        })
    return files


def to_central_time(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        if iso_str.endswith("Z"):
            dt = datetime.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        else:
            dt = datetime.datetime.fromisoformat(iso_str)
        central = dt.astimezone(ZoneInfo("America/Chicago"))
        return central.strftime("%Y-%m-%d %I:%M %p %Z")
    except (ValueError, TypeError):
        return iso_str


def format_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


@app.route("/")
def index():
    env = load_env()
    if not env or "URL" not in env or "NSGR_USER" not in env:
        return render_template(
            "dashboard.html",
            error="Missing .env or URL/NSGR_USER. Copy .env.example to .env and set credentials.",
            jobs=[],
        )

    base = env["URL"].rstrip("/")
    user = env["NSGR_USER"]
    path = f"/job/{user}?expand=true"

    try:
        xml_text = nsg_get(path, env)
    except requests.RequestException as e:
        return render_template("dashboard.html", error=str(e), jobs=[])

    jobs = parse_job_list(xml_text)
    for j in jobs:
        if j.get("submitted"):
            j["submitted"] = to_central_time(j["submitted"])
        self_url = j.get("self_url")
        if not j.get("name") and self_url:
            try:
                self_path = self_url[len(base):] if self_url.startswith(base) else urlparse(self_url).path
                job_xml = nsg_get(self_path, env)
                job_root = ET.fromstring(job_xml)
                for e in job_root.iter():
                    if _local_tag(e.tag).lower() == "clientjobid":
                        j["name"] = _text(e) or e.get("value", "")
                        break
            except Exception:
                pass
        j.pop("self_url", None)

    for j in jobs:
        j["file_size"] = ""
        j["output_files"] = []
        j["primary_download"] = None
        if j.get("results_url") and j.get("terminal"):
            try:
                ru = j["results_url"]
                if ru.startswith(base):
                    res_path = ru[len(base):] or "/"
                elif ru.startswith("http"):
                    res_path = urlparse(ru).path or "/"
                else:
                    res_path = ru if ru.startswith("/") else "/" + ru
                res_xml = nsg_get(res_path, env)
                files = parse_results_list(res_xml, f"{base}/job/{user}/{j['job_handle']}")
                if files:
                    largest = max(files, key=lambda x: x["size"])
                    largest["is_primary"] = True
                seen = {}
                for f in files:
                    key = (f["name"], f["size"])
                    seen[key] = seen.get(key, 0) + 1
                for i, f in enumerate(files):
                    key = (f["name"], f["size"])
                    if seen[key] > 1:
                        f["label"] = f"{f['name']} #{i + 1} ({f['size_str']})"
                    else:
                        f["label"] = f"{f['name']} ({f['size_str']})"
                    if f.get("is_primary"):
                        f["label"] = "★ " + f["label"]
                        f["title_attr"] = "Main results (download this)"
                j["output_files"] = files
                total = sum(f["size"] for f in files)
                j["file_size"] = format_size(total)
                primary = None
                for f in files:
                    if "output" in (f["name"] or "").lower() and "tar" in (f["name"] or ""):
                        primary = f
                        break
                if not primary and files:
                    primary = max(files, key=lambda x: x["size"])
                if primary:
                    j["primary_download"] = {
                        "doc_id": primary["doc_id"],
                        "name": primary["name"],
                        "size": primary["size"],
                    }
            except Exception:
                j["file_size"] = "—"
                j["primary_download"] = None

    return render_template("dashboard.html", jobs=jobs, error=None)


@app.route("/download/<job_handle>/<doc_id>")
def download(job_handle, doc_id):
    env = load_env()
    if not env:
        return "Configuration error", 500
    user = env["NSGR_USER"]
    path = f"/job/{user}/{job_handle}/output/{doc_id}"
    try:
        r = nsg_get_stream(path, env)
        cd = r.headers.get("Content-Disposition")
        filename = f"{job_handle}_{doc_id}.bin"
        if cd and "filename=" in cd:
            m = re.search(r'filename[*]?=["\']?([^"\';]+)', cd)
            if m:
                filename = m.group(1).strip()
        headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
        if r.headers.get("Content-Type"):
            headers["Content-Type"] = r.headers["Content-Type"]
        return Response(
            r.iter_content(chunk_size=8192),
            headers=headers,
            status=r.status_code,
        )
    except requests.RequestException as e:
        return str(e), 502


if __name__ == "__main__":
    app.run(debug=True, port=5001)
