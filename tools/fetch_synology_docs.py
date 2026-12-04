#!/usr/bin/env python3
"""Lädt die offiziellen Synology-Entwicklerdokumentationen und bereitet sie auf.

Ergebnis unter docs/synology/:
  pdf/              Original-PDFs (unverändert)
  text/             Volltext je PDF als Markdown mit Seitenmarkern (<!-- page N -->)
  developer-guide/  Online-"Package Developer Guide" (help.synology.com) als Markdown
  manifest.json     Quelle, SHA-256, Seitenzahl, Datum je Dokument
  API_INDEX.md      Alle SYNO.*-API-Namen -> Dokument und Seiten

Voraussetzungen: curl, pdftotext/pdfinfo (poppler-utils), Python-Pakete
beautifulsoup4 und markdownify. Aufruf:  python3 tools/fetch_synology_docs.py
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from markdownify import markdownify

ROOT = Path(__file__).resolve().parent.parent / "docs" / "synology"
DL = "https://global.download.synology.com/download/Document/Software/DeveloperGuide"
GUIDE = "https://help.synology.com/developer-guide/"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"

# id -> (Titel, Bereich, URL-Pfad). Die Liste entspricht dem Synology Dev Center
# (https://www.synology.com/en-global/support/developer) plus zwei dort nicht
# verlinkten, aber offiziell gehosteten Guides (Surveillance/Video Station).
PDFS = {
    "dsm-login-web-api": ("DSM Login Web API Guide", "DSM", "Os/DSM/All/enu/DSM_Login_Web_API_Guide_enu.pdf"),
    "dsm-developer-guide-7": ("DSM Developer Guide 7 (Paketentwicklung)", "DSM", "Os/DSM/All/enu/DSM_Developer_Guide_7_enu.pdf"),
    "dsm-cli-guide": ("DiskStation Administration CLI Guide", "DSM", "Firmware/DSM/All/enu/Synology_DiskStation_Administration_CLI_Guide.pdf"),
    "dsm-snmp-mib-guide": ("DiskStation SNMP MIB Guide", "DSM", "Firmware/DSM/All/enu/Synology_DiskStation_MIB_Guide.pdf"),
    "file-station-api": ("File Station API Guide", "Paket", "Package/FileStation/All/enu/Synology_File_Station_API_Guide.pdf"),
    "download-station-web-api": ("Download Station Web API", "Paket", "Package/DownloadStation/All/enu/Synology_Download_Station_Web_API.pdf"),
    "download-station-search-module": ("Download Station Search Module Guide (DLM)", "Paket", "Package/DownloadStation/All/enu/DLM_Guide.pdf"),
    "download-station-file-hosting-module": ("Download Station File Hosting Module Guide", "Paket", "Package/DownloadStation/All/enu/Developer_Guide_to_File_Hosting_Module.pdf"),
    "surveillance-station-web-api": ("Surveillance Station Web API", "Paket", "Package/SurveillanceStation/All/enu/Surveillance_Station_Web_API.pdf"),
    "virtual-machine-manager-api": ("Virtual Machine Manager API Guide", "Paket", "Package/Virtualization/All/enu/Synology_Virtual_Machine_Manager_API_Guide.pdf"),
    "calendar-api": ("Synology Calendar API Guide", "Paket", "Package/Calendar/All/enu/Calendar_API_Guide_enu.pdf"),
    "sso-server-api": ("SSO Server API Guide", "Paket", "Package/SSOServer/All/enu/Synology_SSO_API_Guide.pdf"),
    "video-station-api": ("Video Station API (Plugin-Guide)", "Paket", "Package/VideoStation/All/enu/Synology_Video_Station_API_enu.pdf"),
    "audio-station-lyrics-module": ("Audio Station Lyrics Module Guide", "Paket", "Package/AudioStation/All/enu/AS_Guide.pdf"),
}

API_RE = re.compile(r"\bSYNO\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*")


def fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["curl", "-sS", "-L", "--fail", "--retry", "3", "--max-time", "300", "-A", UA, "-o", str(dest), url],
        check=True,
    )


def page_ranges(pages: list[int]) -> str:
    out, start, prev = [], pages[0], pages[0]
    for p in pages[1:] + [None]:
        if p is not None and p == prev + 1:
            prev = p
            continue
        out.append(str(start) if start == prev else f"{start}–{prev}")
        if p is not None:
            start = prev = p
    return ", ".join(out)


def do_pdfs() -> tuple[list[dict], dict]:
    manifest, index = [], defaultdict(lambda: defaultdict(list))
    for doc_id, (title, area, path) in PDFS.items():
        url = f"{DL}/{path}"
        pdf = ROOT / "pdf" / f"{doc_id}.pdf"
        print(f"PDF  {doc_id}", file=sys.stderr)
        fetch(url, pdf)
        if pdf.read_bytes()[:4] != b"%PDF":
            raise SystemExit(f"Kein PDF: {url}")
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        meta = dict(l.split(":", 1) for l in info.splitlines() if ":" in l)
        raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        pages = raw.split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        parts = [f"# {title}\n\nQuelle: <{url}>  \nOriginal: `../pdf/{doc_id}.pdf` ({len(pages)} Seiten)\n"]
        for n, text in enumerate(pages, 1):
            text = "\n".join(l.rstrip() for l in text.splitlines()).strip("\n")
            parts.append(f"<!-- page {n} -->\n\n```text\n{text}\n```\n")
            for api in set(API_RE.findall(text)):
                index[api.rstrip(".")][doc_id].append(n)
        (ROOT / "text").mkdir(exist_ok=True)
        (ROOT / "text" / f"{doc_id}.md").write_text("\n".join(parts), encoding="utf-8")
        manifest.append({
            "id": doc_id, "title": title, "area": area, "url": url,
            "pdf": f"pdf/{doc_id}.pdf", "text": f"text/{doc_id}.md",
            "pages": len(pages), "pdf_created": meta.get("CreationDate", "").strip(),
            "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
        })
    return manifest, index


def do_guide() -> dict:
    out = ROOT / "developer-guide"
    tmp = out / ".index.html"
    fetch(GUIDE, tmp)
    soup = BeautifulSoup(tmp.read_text(encoding="utf-8"), "html.parser")
    tmp.unlink()
    title = soup.title.get_text(strip=True) if soup.title else ""
    toc, seen = [], set()
    for li in soup.select("ul.summary li.chapter"):
        a = li.find("a", href=True)
        if not a:
            continue
        href = a["href"].split("#")[0]
        if href in ("./", ""):
            href = "index.html"
        if href.startswith("http") or href in seen:
            continue
        seen.add(href)
        toc.append((href, " ".join(a.get_text().split()), len(li.find_parents("ul")) - 1))
    summary = [f"# Package Developer Guide – Inhalt\n\nQuelle: <{GUIDE}> ({len(toc)} Seiten)\n"]
    for href, name, depth in toc:
        print(f"HTML {href}", file=sys.stderr)
        page = out / ".page.html"
        fetch(urljoin(GUIDE, href), page)
        psoup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        page.unlink()
        sec = psoup.select_one("section.markdown-section")
        if sec is None:
            raise SystemExit(f"Kein Inhalt: {href}")
        base = urljoin(GUIDE, href)
        for img in sec.find_all("img", src=True):
            img["src"] = urljoin(base, img["src"])
        for a in sec.find_all("a", href=True):
            h = a["href"]
            if not re.match(r"^(https?:|mailto:|#)", h):
                a["href"] = re.sub(r"\.html(?=#|$)", ".md", h)
        md = markdownify(str(sec), heading_style="ATX", code_language_callback=lambda el: (el.get("class") or [""])[0].replace("lang-", ""))
        md = re.sub(r"\n{3,}", "\n\n", md).strip()
        dest = out / re.sub(r"\.html$", ".md", href)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"<!-- Quelle: {base} -->\n\n{md}\n", encoding="utf-8")
        summary.append(f"{'  ' * depth}- [{name}]({dest.relative_to(out).as_posix()})")
    (out / "SUMMARY.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    return {"id": "package-developer-guide-web", "title": "Package Developer Guide (online)",
            "area": "DSM", "url": GUIDE, "dir": "developer-guide/", "pages": len(toc), "html_title": title}


def write_index(manifest: list[dict], index: dict) -> None:
    titles = {m["id"]: m["title"] for m in manifest}
    lines = ["# Synology Web-API-Index", "",
             "Automatisch erzeugt von `tools/fetch_synology_docs.py`. Jede `SYNO.*`-API mit Dokument und",
             "PDF-Seiten; im Volltext nach `<!-- page N -->` springen.", ""]
    by_doc = defaultdict(list)
    for api, docs in index.items():
        by_doc[max(docs, key=lambda d: len(docs[d]))].append(api)
    for doc_id in [m["id"] for m in manifest if m["id"] in by_doc]:
        lines += [f"## {titles[doc_id]}", "", f"Volltext: [`text/{doc_id}.md`](text/{doc_id}.md)", "",
                  "| API | Seiten | auch erwähnt in |", "|---|---|---|"]
        for api in sorted(by_doc[doc_id]):
            others = ", ".join(f"`{d}`" for d in index[api] if d != doc_id)
            lines.append(f"| `{api}` | {page_ranges(sorted(index[api][doc_id]))} | {others} |")
        lines.append("")
    (ROOT / "API_INDEX.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    manifest, index = do_pdfs()
    manifest.append(do_guide())
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_index(manifest, index)
    print(f"Fertig: {len(manifest)} Dokumente, {len(index)} APIs", file=sys.stderr)


if __name__ == "__main__":
    main()
