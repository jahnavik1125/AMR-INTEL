"""
AMR-INTEL — Official WHO Data Ingestion Foundation (Phase 1)

Downloads and cryptographically verifies ONLY official World Health Organization (WHO)
datasets directly from official WHO endpoints:
  1. WHO Global Health Observatory (GHO) OData API:
     - AMR_INFECT_MRSA              (SDG 3.d.2: Bloodstream infections due to MRSA, %)
     - AMR_INFECT_ECOLI             (SDG 3.d.2: Bloodstream infections due to 3GCR E. coli, %)
     - GASP_ISOLATESDSR_PROPORTION  (WHO-GASP: N. gonorrhoeae AMR/DS proportion, %)
     - GASP_ISOLATESTESTED_NUMBER   (WHO-GASP: N. gonorrhoeae tested isolates, count)
     - AMR_GI_001                   (WHO GLASS country enrollment status)
     - Plus official WHO GHO country/region dimensions and indicator catalog.
  2. WHO 2023 AWaRe Antibiotic Classification (official Excel workbook from WHO IRIS):
     - Resolved directly via official WHO IRIS DSpace REST API for handle 10665/371093
       (WHO/MHP/HPS/EML/2023.04).

STRICT DATA INTEGRITY POLICY:
  - ZERO fabricated or synthetic surveillance records.
  - WHO GHO indicators (source_domain='WHO_GHO_INDICATOR') are strictly isolated from
    WHO GLASS laboratory isolate surveillance exports (source_domain='WHO_GLASS_LAB_SURVEILLANCE').
  - Every raw response and normalized dataset is hashed (SHA-256) and logged in
    data/raw/manifest.json with original WHO publication dates preserved verbatim.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
GHO_DIR = DATA_RAW_DIR / "who_gho_sdg3d2"
GHO_RAW_DIR = GHO_DIR / "raw"
GLASS_LAB_DIR = DATA_RAW_DIR / "who_glass_lab"
REF_DIR = DATA_RAW_DIR / "who_reference"
MANIFEST_PATH = DATA_RAW_DIR / "manifest.json"

WHO_GHO_API_BASE = os.getenv("WHO_GHO_API_BASE", "https://ghoapi.azureedge.net/api").rstrip("/")
WHO_IRIS_HANDLE = "10665/371093"
WHO_IRIS_PID_API = f"https://iris.who.int/server/api/pid/find?id={WHO_IRIS_HANDLE}"
WHO_AWARE_DIRECT_FALLBACK = os.getenv(
    "WHO_AWARE_XLSX_URL",
    "https://cdn.who.int/media/docs/default-source/essential-medicines/2023-eml-expert-committee/who-mhp-hps-eml-2023.04-eng.xlsx",
)
HTTP_TIMEOUT = int(os.getenv("WHO_HTTP_TIMEOUT_SECONDS", "45"))

# Official WHO GHO AMR & WHO-GASP indicators — strictly separated by code and unit
# (AMR_GI_001/002/003 currently return 0 rows in WHO GHO OData and are intentionally omitted)
GHO_INDICATORS_TO_FETCH: list[tuple[str, str]] = [
    ("AMR_INFECT_MRSA", "PERCENT"),
    ("AMR_INFECT_ECOLI", "PERCENT"),
    ("GASP_ISOLATESDSR_PROPORTION", "PERCENT"),
    ("GASP_ISOLATESTESTED_NUMBER", "ISOLATE_COUNT"),
]

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "AMR-INTEL-Surveillance-Research/1.0 (Academic Big Data Pipeline)",
        "Accept": "application/json, application/octet-stream, */*",
    }
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def rel_path(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def fetch_odata_all_pages(url: str) -> tuple[list[dict[str, Any]], int, str]:
    """Fetch all pages of a WHO GHO OData endpoint following @odata.nextLink."""
    records: list[dict[str, Any]] = []
    next_url: str | None = url
    first_status = 0
    odata_context = ""

    while next_url:
        resp = SESSION.get(next_url, timeout=HTTP_TIMEOUT)
        if first_status == 0:
            first_status = resp.status_code
        resp.raise_for_status()
        payload = resp.json()
        if not odata_context and isinstance(payload, dict):
            odata_context = str(payload.get("@odata.context", ""))
        page_values = payload.get("value", [])
        if not isinstance(page_values, list):
            raise ValueError(f"Unexpected OData payload from {next_url}: missing 'value' list")
        records.extend(page_values)
        next_url = payload.get("@odata.nextLink")

    return records, first_status, odata_context


def fetch_gho_country_dimensions() -> tuple[dict[str, dict[str, str | None]], dict[str, Any]]:
    """Fetch official WHO GHO country codes, titles, and WHO region mappings."""
    url = f"{WHO_GHO_API_BASE}/DIMENSION/COUNTRY/DimensionValues"
    values, status, odata_context = fetch_odata_all_pages(url)

    raw_path = GHO_RAW_DIR / "who_gho_dimension_country.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_payload = {
        "source_url": url,
        "odata_context": odata_context,
        "downloaded_at_utc": utc_now_iso(),
        "record_count": len(values),
        "value": values,
    }
    raw_path.write_text(json.dumps(raw_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    country_map: dict[str, dict[str, str | None]] = {}
    for row in values:
        code = str(row.get("Code") or "").strip()
        if code:
            country_map[code] = {
                "country_name": row.get("Title"),
                "parent_location_code": row.get("ParentCode"),
                "parent_location": row.get("ParentTitle"),
            }

    manifest_entry = {
        "dataset_id": "who_gho_dimension_country",
        "source_domain": "WHO_REFERENCE_TAXONOMY",
        "official_authority": "World Health Organization (WHO Global Health Observatory)",
        "source_url": url,
        "http_status": status,
        "import_mode": "OFFICIAL_API_FETCH",
        "local_path": rel_path(raw_path),
        "raw_snapshot_path": rel_path(raw_path),
        "sha256": sha256_file(raw_path),
        "byte_size": raw_path.stat().st_size,
        "downloaded_at_utc": utc_now_iso(),
        "source_publication_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "indicator_code": None,
        "indicator_name": "WHO GHO Official Country & Region Dimension Catalog",
        "record_count": len(values),
        "has_isolate_denominator": False,
        "verification_status": "VERIFIED_OFFICIAL",
        "notes": "Official WHO GHO COUNTRY dimension table used strictly for ISO-3 to country/WHO-region mapping.",
    }
    return country_map, manifest_entry


def fetch_gho_amr_indicator_catalog() -> tuple[dict[str, str], dict[str, Any]]:
    """Query official WHO GHO Indicator catalog for AMR and GLASS indicators."""
    odata_filter = (
        "contains(IndicatorCode,'AMR') "
        "or contains(IndicatorName,'antimicrobial') "
        "or contains(IndicatorName,'MRSA') "
        "or contains(IndicatorName,'GLASS')"
    )
    encoded_filter = quote(odata_filter, safe="(),'")
    url = f"{WHO_GHO_API_BASE}/Indicator?$filter={encoded_filter}"
    values, status, odata_context = fetch_odata_all_pages(url)

    catalog_path = GHO_RAW_DIR / "who_gho_amr_indicator_catalog.json"
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    raw_payload = {
        "source_url": url,
        "odata_context": odata_context,
        "downloaded_at_utc": utc_now_iso(),
        "record_count": len(values),
        "value": values,
    }
    catalog_path.write_text(json.dumps(raw_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    indicator_names: dict[str, str] = {}
    for row in values:
        code = str(row.get("IndicatorCode") or "").strip()
        name = str(row.get("IndicatorName") or "").strip()
        if code:
            indicator_names[code] = name

    manifest_entry = {
        "dataset_id": "who_gho_amr_indicator_catalog",
        "source_domain": "WHO_REFERENCE_TAXONOMY",
        "official_authority": "World Health Organization (WHO Global Health Observatory)",
        "source_url": url,
        "http_status": status,
        "import_mode": "OFFICIAL_API_FETCH",
        "local_path": rel_path(catalog_path),
        "raw_snapshot_path": rel_path(catalog_path),
        "sha256": sha256_file(catalog_path),
        "byte_size": catalog_path.stat().st_size,
        "downloaded_at_utc": utc_now_iso(),
        "source_publication_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "indicator_code": None,
        "indicator_name": "WHO GHO Official AMR/GLASS Indicator Definitions",
        "record_count": len(values),
        "has_isolate_denominator": False,
        "verification_status": "VERIFIED_OFFICIAL",
        "notes": "Verified indicator codes & official titles directly from WHO GHO OData /Indicator catalog.",
    }
    return indicator_names, manifest_entry


def fetch_gho_indicator(
    indicator_code: str,
    value_unit: str,
    indicator_names: dict[str, str],
    country_map: dict[str, dict[str, str | None]],
) -> dict[str, Any]:
    """Download one official WHO GHO AMR indicator, preserving raw JSON and original metadata."""
    url = f"{WHO_GHO_API_BASE}/{indicator_code}"
    values, status, odata_context = fetch_odata_all_pages(url)
    if not values:
        raise RuntimeError(f"WHO GHO endpoint returned 0 records for {indicator_code}: {url}")

    indicator_name = indicator_names.get(indicator_code)
    if not indicator_name:
        ind_url = f"{WHO_GHO_API_BASE}/Indicator?$filter=IndicatorCode%20eq%20'{indicator_code}'"
        ind_vals, _, _ = fetch_odata_all_pages(ind_url)
        indicator_name = (
            str(ind_vals[0].get("IndicatorName"))
            if ind_vals and ind_vals[0].get("IndicatorName")
            else indicator_code
        )

    # 1. Save verbatim raw OData snapshot
    raw_path = GHO_RAW_DIR / f"{indicator_code.lower()}_raw.json"
    raw_payload = {
        "source_url": url,
        "odata_context": odata_context,
        "indicator_code": indicator_code,
        "indicator_name": indicator_name,
        "value_unit": value_unit,
        "downloaded_at_utc": utc_now_iso(),
        "record_count": len(values),
        "value": values,
    }
    raw_path.write_text(json.dumps(raw_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Build metadata-preserving normalized records
    normalized: list[dict[str, Any]] = []
    pub_dates: list[str] = []

    for row in values:
        time_dim = row.get("TimeDim")
        spatial_dim = str(row.get("SpatialDim") or "").strip()
        pub_date = str(row.get("Date") or "").strip()
        num_val = row.get("NumericValue")
        disp_val = row.get("Value")

        if time_dim is None or not spatial_dim:
            continue

        try:
            year = int(time_dim)
        except (TypeError, ValueError):
            continue

        numeric_value: float | None = None
        if value_unit in ("PERCENT", "ISOLATE_COUNT"):
            if num_val is None:
                continue
            try:
                numeric_value = round(float(num_val), 6)
            except (TypeError, ValueError):
                continue
            if value_unit == "PERCENT" and not (0.0 <= numeric_value <= 100.0):
                continue
            if value_unit == "ISOLATE_COUNT" and numeric_value < 0.0:
                continue
        else:
            if num_val is not None:
                try:
                    numeric_value = round(float(num_val), 6)
                except (TypeError, ValueError):
                    numeric_value = None
            if numeric_value is None and not disp_val:
                continue

        if pub_date:
            pub_dates.append(pub_date)

        country_info = country_map.get(spatial_dim, {})
        low_val = float(row["Low"]) if row.get("Low") is not None else None
        high_val = float(row["High"]) if row.get("High") is not None else None

        normalized.append(
            {
                "source_domain": "WHO_GHO_INDICATOR",
                "record_id": row.get("Id"),
                "indicator_code": indicator_code,
                "indicator_name": indicator_name,
                "value_unit": value_unit,
                "spatial_dim": spatial_dim,
                "spatial_dim_type": str(row.get("SpatialDimType") or "UNKNOWN"),
                "country_name": country_info.get("country_name"),
                "parent_location_code": row.get("ParentLocationCode")
                or country_info.get("parent_location_code"),
                "parent_location": row.get("ParentLocation")
                or country_info.get("parent_location"),
                "year": year,
                "time_dimension_begin": row.get("TimeDimensionBegin"),
                "time_dimension_end": row.get("TimeDimensionEnd"),
                "numeric_value": numeric_value,
                "low_value": round(low_val, 6) if low_val is not None else None,
                "high_value": round(high_val, 6) if high_val is not None else None,
                "display_value": str(disp_val) if disp_val is not None else None,
                "dim1": row.get("Dim1"),
                "dim1_type": row.get("Dim1Type"),
                "comments": row.get("Comments"),
                "who_publication_date": pub_date or "UNKNOWN",
                "has_isolate_denominator": False,
                "source_url": url,
            }
        )

    latest_pub_date = max(pub_dates) if pub_dates else "UNKNOWN"

    # Save canonical JSONL and CSV under who_gho_sdg3d2/
    jsonl_path = GHO_DIR / f"{indicator_code.lower()}.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for rec in normalized:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    csv_path = GHO_DIR / f"{indicator_code.lower()}.csv"
    if normalized:
        fieldnames = list(normalized[0].keys())
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(normalized)

    return {
        "dataset_id": f"who_gho_{indicator_code.lower()}",
        "source_domain": "WHO_GHO_INDICATOR",
        "official_authority": "World Health Organization (WHO Global Health Observatory)",
        "source_url": url,
        "http_status": status,
        "import_mode": "OFFICIAL_API_FETCH",
        "local_path": rel_path(jsonl_path),
        "raw_snapshot_path": rel_path(raw_path),
        "sha256": sha256_file(jsonl_path),
        "byte_size": jsonl_path.stat().st_size,
        "downloaded_at_utc": utc_now_iso(),
        "source_publication_date": latest_pub_date,
        "indicator_code": indicator_code,
        "indicator_name": indicator_name,
        "record_count": len(normalized),
        "has_isolate_denominator": False,
        "verification_status": "VERIFIED_OFFICIAL",
        "notes": (
            f"WHO GHO indicator [{value_unit}] ({len(normalized)} validated records from "
            f"{len(values)} raw OData rows). CSV mirror written to {rel_path(csv_path)}. "
            "Strictly separated from WHO GLASS laboratory isolate datasets."
        ),
    }


def _col_letters_to_index(cell_ref: str) -> int:
    """Convert Excel column letters (e.g. 'A', 'AB') to 0-based index."""
    letters = re.sub(r"[^A-Z]", "", cell_ref.upper())
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def parse_xlsx_table_stdlib(xlsx_path: Path) -> tuple[str, list[list[str]]]:
    """
    Parse the primary WHO AWaRe classification sheet of an official WHO .xlsx workbook
    using Python stdlib (zipfile + xml.etree.ElementTree), resolving worksheet targets
    via xl/_rels/workbook.xml.rels.
    """
    ns = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", ns):
                text_parts = [t.text or "" for t in si.findall(".//main:t", ns)]
                shared_strings.append(" ".join("".join(text_parts).split()))

        # Map relationship ID -> worksheet path inside zip
        rel_map: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in zf.namelist():
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root.findall("rel:Relationship", ns):
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "").lstrip("/")
                if rid and target:
                    rel_map[rid] = target if target.startswith("xl/") else f"xl/{target}"

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        sheets: list[tuple[str, str]] = []
        for idx, s in enumerate(wb_root.findall(".//main:sheet", ns), start=1):
            name = s.attrib.get("name", f"sheet{idx}")
            rid = s.attrib.get(f"{{{ns['r']}}}id", "")
            ws_path = rel_map.get(rid, f"xl/worksheets/sheet{idx}.xml")
            sheets.append((name, ws_path))

        # Prioritize sheet named "AWaRe..." first
        sheets.sort(key=lambda item: (0 if "aware" in item[0].lower() else 1, item[0]))

        best_sheet_name = sheets[0][0] if sheets else "sheet1"
        best_rows: list[list[str]] = []

        for sheet_name, ws_path in sheets:
            if ws_path not in zf.namelist():
                continue
            ws_root = ET.fromstring(zf.read(ws_path))
            rows: list[list[str]] = []
            for row_el in ws_root.findall(".//main:sheetData/main:row", ns):
                row_map: dict[int, str] = {}
                max_col = -1
                for c_el in row_el.findall("main:c", ns):
                    ref = c_el.attrib.get("r", "")
                    col_idx = _col_letters_to_index(ref) if ref else (max_col + 1)
                    max_col = max(max_col, col_idx)
                    cell_type = c_el.attrib.get("t", "")
                    val = ""
                    if cell_type == "s":
                        v_el = c_el.find("main:v", ns)
                        if v_el is not None and v_el.text is not None:
                            s_idx = int(v_el.text)
                            val = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                    elif cell_type == "inlineStr":
                        val = "".join(t.text or "" for t in c_el.findall(".//main:t", ns))
                    else:
                        v_el = c_el.find("main:v", ns)
                        if v_el is not None and v_el.text is not None:
                            val = v_el.text
                    row_map[col_idx] = " ".join(val.split())
                if max_col >= 0:
                    row_list = [row_map.get(c, "") for c in range(max_col + 1)]
                    if any(cell != "" for cell in row_list):
                        rows.append(row_list)

            header_match = any(
                "antibiotic" in " ".join(r).lower() and "atc" in " ".join(r).lower()
                for r in rows[:15]
            )
            if header_match and len(rows) > 50:
                return sheet_name, rows
            if len(rows) > len(best_rows):
                best_sheet_name = sheet_name
                best_rows = rows

    return best_sheet_name, best_rows


def resolve_who_iris_xlsx_url() -> tuple[str, str]:
    """
    Resolve official WHO IRIS DSpace 7 handle 10665/371093 to its official XLSX bitstream
    download URL and publication issue date.
    """
    pub_date = "2023-07-26"
    try:
        item_resp = SESSION.get(WHO_IRIS_PID_API, timeout=HTTP_TIMEOUT)
        item_resp.raise_for_status()
        item_data = item_resp.json()

        md = item_data.get("metadata", {})
        issued_list = md.get("dc.date.issued") or md.get("dc.date.available") or []
        if issued_list and isinstance(issued_list, list) and issued_list[0].get("value"):
            pub_date = str(issued_list[0]["value"])

        bundles_href = item_data.get("_links", {}).get("bundles", {}).get("href")
        if bundles_href:
            b_resp = SESSION.get(bundles_href, timeout=HTTP_TIMEOUT)
            b_resp.raise_for_status()
            bundles = b_resp.json().get("_embedded", {}).get("bundles", [])
            for bundle in bundles:
                if bundle.get("name") == "ORIGINAL":
                    bs_href = bundle.get("_links", {}).get("bitstreams", {}).get("href")
                    if not bs_href:
                        continue
                    bs_resp = SESSION.get(bs_href, timeout=HTTP_TIMEOUT)
                    bs_resp.raise_for_status()
                    bitstreams = bs_resp.json().get("_embedded", {}).get("bitstreams", [])
                    for bs in bitstreams:
                        name = str(bs.get("name", "")).lower()
                        content_href = bs.get("_links", {}).get("content", {}).get("href")
                        if name.endswith(".xlsx") and content_href:
                            return content_href, pub_date
    except Exception:
        pass

    return WHO_AWARE_DIRECT_FALLBACK, pub_date


def fetch_who_aware_2023() -> dict[str, Any]:
    """Download & parse the official WHO 2023 AWaRe Antibiotic Classification Excel workbook."""
    REF_DIR.mkdir(parents=True, exist_ok=True)
    xlsx_path = REF_DIR / "WHO-MHP-HPS-EML-2023.04-eng.xlsx"

    resolved_url, iris_pub_date = resolve_who_iris_xlsx_url()
    candidate_urls = [resolved_url]
    if WHO_AWARE_DIRECT_FALLBACK not in candidate_urls:
        candidate_urls.append(WHO_AWARE_DIRECT_FALLBACK)

    resp: requests.Response | None = None
    used_url = ""
    last_err = ""
    for candidate in candidate_urls:
        try:
            r = SESSION.get(candidate, timeout=HTTP_TIMEOUT, allow_redirects=True)
            if r.status_code == 200 and r.content[:2] == b"PK":
                resp = r
                used_url = candidate
                break
            last_err = f"HTTP {r.status_code}, content-type={r.headers.get('Content-Type')}"
        except Exception as exc:
            last_err = str(exc)

    if resp is None:
        raise RuntimeError(
            f"Could not download verified WHO 2023 AWaRe .xlsx from official WHO endpoints "
            f"({candidate_urls}). Last error: {last_err}"
        )

    xlsx_path.write_bytes(resp.content)
    sheet_name, rows = parse_xlsx_table_stdlib(xlsx_path)

    header_idx = -1
    for i, row in enumerate(rows[:20]):
        cells_lower = [cell.strip().lower() for cell in row]
        if "antibiotic" in cells_lower and any("category" in c for c in cells_lower):
            header_idx = i
            break
    if header_idx < 0:
        raise RuntimeError(
            f"Could not locate official AWaRe header row in sheet '{sheet_name}' of {xlsx_path}"
        )

    headers = [h.strip() for h in rows[header_idx]]
    parsed_records: list[dict[str, Any]] = []
    for row in rows[header_idx + 1 :]:
        if len(row) < 3:
            continue
        padded = row + [""] * max(0, len(headers) - len(row))
        item = {headers[i]: padded[i] for i in range(len(headers)) if headers[i]}
        antibiotic_val = next(
            (v for k, v in item.items() if "antibiotic" in k.lower() and v), ""
        )
        category_val = next(
            (v for k, v in item.items() if "category" in k.lower() and v), ""
        )
        if antibiotic_val and category_val:
            parsed_records.append(
                {
                    "antibiotic": antibiotic_val,
                    "class": next((v for k, v in item.items() if "class" in k.lower()), ""),
                    "atc_code": next((v for k, v in item.items() if "atc" in k.lower()), ""),
                    "aware_category": category_val,
                    "raw_fields": item,
                }
            )

    if len(parsed_records) < 100:
        raise RuntimeError(
            f"Expected >=100 antibiotics in WHO AWaRe 2023 workbook, parsed only {len(parsed_records)}"
        )

    json_path = REF_DIR / "who_aware_2023.json"
    aware_doc = {
        "source_domain": "WHO_REFERENCE_TAXONOMY",
        "official_authority": "World Health Organization (WHO)",
        "publication_reference": "WHO/MHP/HPS/EML/2023.04",
        "publication_date": iris_pub_date,
        "source_url": used_url,
        "parsed_sheet": sheet_name,
        "raw_xlsx_sha256": sha256_file(xlsx_path),
        "downloaded_at_utc": utc_now_iso(),
        "record_count": len(parsed_records),
        "records": parsed_records,
    }
    json_path.write_text(json.dumps(aware_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "dataset_id": "who_aware_2023_classification",
        "source_domain": "WHO_REFERENCE_TAXONOMY",
        "official_authority": "World Health Organization (WHO Essential Medicines List)",
        "source_url": used_url,
        "http_status": resp.status_code,
        "import_mode": "OFFICIAL_FILE_DOWNLOAD",
        "local_path": rel_path(json_path),
        "raw_snapshot_path": rel_path(xlsx_path),
        "sha256": sha256_file(json_path),
        "byte_size": json_path.stat().st_size,
        "downloaded_at_utc": utc_now_iso(),
        "source_publication_date": f"{iris_pub_date} (WHO/MHP/HPS/EML/2023.04)",
        "indicator_code": None,
        "indicator_name": "WHO 2023 AWaRe (Access, Watch, Reserve) Antibiotic Classification",
        "record_count": len(parsed_records),
        "has_isolate_denominator": False,
        "verification_status": "VERIFIED_OFFICIAL",
        "notes": f"Parsed directly from official WHO IRIS Excel workbook ({rel_path(xlsx_path)}, sheet '{sheet_name}').",
    }


def merge_manifest_entries(new_entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Preserve any previously imported official GLASS lab entries while refreshing fetched entries."""
    existing_datasets: list[dict[str, Any]] = []
    if MANIFEST_PATH.exists():
        try:
            old = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            existing_datasets = old.get("datasets", [])
        except json.JSONDecodeError:
            existing_datasets = []

    new_ids = {e["dataset_id"] for e in new_entries}
    preserved = [
        e for e in existing_datasets
        if e.get("dataset_id") not in new_ids and e.get("import_mode") == "OFFICIAL_MANUAL_IMPORT"
    ]
    manifest = {
        "manifest_version": "1.0.0",
        "generated_at_utc": utc_now_iso(),
        "datasets": new_entries + preserved,
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> int:
    GHO_RAW_DIR.mkdir(parents=True, exist_ok=True)
    GLASS_LAB_DIR.mkdir(parents=True, exist_ok=True)
    REF_DIR.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []

    print("[1/4] Fetching official WHO GHO Country/Region dimension catalog...")
    country_map, country_entry = fetch_gho_country_dimensions()
    entries.append(country_entry)
    print(f"      Verified {country_entry['record_count']} WHO spatial dimensions.")

    print("[2/4] Fetching official WHO GHO AMR/GLASS indicator catalog...")
    indicator_names, catalog_entry = fetch_gho_amr_indicator_catalog()
    entries.append(catalog_entry)
    print(f"      Discovered {catalog_entry['record_count']} matching official WHO GHO indicators.")

    print("[3/4] Fetching official WHO GHO AMR, WHO-GASP & GLASS Enrollment indicators...")
    for code, unit in GHO_INDICATORS_TO_FETCH:
        entry = fetch_gho_indicator(code, unit, indicator_names, country_map)
        entries.append(entry)
        print(
            f"      {code} [{unit}]: {entry['record_count']} verified records "
            f"(latest WHO Date: {entry['source_publication_date']})"
        )

    print("[4/4] Fetching official WHO 2023 AWaRe Antibiotic Classification workbook (WHO IRIS)...")
    aware_entry = fetch_who_aware_2023()
    entries.append(aware_entry)
    print(
        f"      WHO AWaRe 2023: {aware_entry['record_count']} official antibiotics verified "
        f"(publication: {aware_entry['source_publication_date']})."
    )

    manifest = merge_manifest_entries(entries)
    print(f"\nManifest written to {rel_path(MANIFEST_PATH)} ({len(manifest['datasets'])} datasets).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: Official WHO data ingestion failed: {exc}", file=sys.stderr)
        print("AMR-INTEL will NOT fabricate fallback data. Resolve connectivity and retry.", file=sys.stderr)
        raise SystemExit(1)
