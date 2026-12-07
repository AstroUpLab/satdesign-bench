#!/usr/bin/env python3
"""Reproducible Real-Flight Dataset Builder for SatDesign-Bench v0.2.0.

Cross-joins three authoritative public aerospace catalogs into a strictly
deduplicated, temporally split (dev <= 2021 vs held_out >= 2022) real-flight
benchmark dataset (`datasets/flight_missions.json`):

  1. GCAT (Jonathan McDowell's General Catalog of Artificial Space Objects)
     - satcat.tsv & psatcat.tsv: verified launch wet mass (MassFlag == ""),
       dry mass (only kept when strictly < wet mass or verified propulsionless),
       physical dimensions, orbital altitude & inclination, mission category.
  2. UCS Satellite Database (Union of Concerned Scientists)
     - ucs_satellites.txt: operating power (W), expected lifetime (yrs),
       detailed mission purpose, dry mass cross-check.
  3. WMO OSCAR/Space REST API (World Meteorological Organization)
     - wmo_all_satellites.json: equator crossing time (ECT -> LTAN),
       EoL lifetime cross-check, Earth-observation instrument metadata.

Usage:
  # Offline using pre-downloaded cache directory:
  python3 scripts/build_flight_dataset.py --cache-dir /path/to/raw_data

  # Online (downloads fresh official catalogs into ./raw_cache first):
  python3 scripts/build_flight_dataset.py --download --cache-dir ./raw_cache
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "datasets" / "flight_missions.json"

GCAT_SATCAT_URL = "https://planet4589.org/space/gcat/tsv/cat/satcat.tsv"
GCAT_PSATCAT_URL = "https://planet4589.org/space/gcat/tsv/cat/psatcat.tsv"
UCS_TXT_URL = "https://www.ucs.org/media/11493"
WMO_API_BASE = "https://space.oscar.wmo.int/api/v1/satellites"

# Stratified target quotas per (split, mission_type, mass_class) to ensure
# balanced coverage across optical EO, SAR, and Comms, and across CubeSat,
# Microsat (30-250 kg), and Smallsat (250-500 kg) without mega-constellation bias.
STRATA_QUOTAS: Dict[Tuple[str, str, str], int] = {
    ("dev", "eo_optical", "cubesat_lt20kg"): 4,
    ("dev", "eo_optical", "microsat_30_250kg"): 10,
    ("dev", "eo_optical", "smallsat_250_500kg"): 4,
    ("dev", "sar", "microsat_30_250kg"): 5,
    ("dev", "sar", "smallsat_250_500kg"): 2,
    ("dev", "comms", "cubesat_lt20kg"): 4,
    ("dev", "comms", "microsat_30_250kg"): 6,
    ("dev", "comms", "smallsat_250_500kg"): 2,
    ("held_out", "eo_optical", "cubesat_lt20kg"): 4,
    ("held_out", "eo_optical", "microsat_30_250kg"): 12,
    ("held_out", "eo_optical", "smallsat_250_500kg"): 5,
    ("held_out", "sar", "microsat_30_250kg"): 8,
    ("held_out", "sar", "smallsat_250_500kg"): 4,
    ("held_out", "comms", "cubesat_lt20kg"): 4,
    ("held_out", "comms", "microsat_30_250kg"): 6,
    ("held_out", "comms", "smallsat_250_500kg"): 2,
}

# Verified curated anchors from SatDesign-Bench v0.1.0 (eoPortal / FCC / SMAD),
# enriched with exact COSPAR IDs and launch years for temporal split consistency.
V01_ANCHORS: List[Dict[str, Any]] = [
    {
        "id": "SMAD-FIRESAT",
        "cospar_id": None,
        "launch_year": 1999,
        "country": "US",
        "name": "FireSat (SMAD Reference Benchmark)",
        "source": "Wertz & Larson, Space Mission Analysis and Design (SMAD 3rd Ed.)",
        "data_sources": ["SMAD-3rd"],
        "mission": {
            "mission_name": "Bench-FireSat",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 700.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 2.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 215.0, "dry_mass_kg": 195.0, "avg_power_w": 110.0, "bus_dims_mm": None},
    },
    {
        "id": "ESA-PROBA-V",
        "cospar_id": "2013-021A",
        "launch_year": 2013,
        "country": "EU",
        "name": "ESA PROBA-V",
        "source": "ESA eoPortal Mission Directory / GCAT",
        "data_sources": ["eoPortal", "GCAT", "WMO-OSCAR"],
        "mission": {
            "mission_name": "Bench-PROBA-V",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 820.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 2.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 138.0, "dry_mass_kg": 138.0, "avg_power_w": 90.0, "bus_dims_mm": [765, 730, 840]},
    },
    {
        "id": "SKYSAT-C",
        "cospar_id": "2016-058E",
        "launch_year": 2016,
        "country": "US",
        "name": "SkySat-C (Planet Labs)",
        "source": "Planet Labs / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-SkySat-C",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 500.0,
            "ltan_hours": 10.5,
            "lifetime_years": 6.0,
            "target_resolution_m": 0.65,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 110.0, "dry_mass_kg": 98.0, "avg_power_w": 100.0, "bus_dims_mm": [600, 600, 950]},
    },
    {
        "id": "SSTL-CARBONITE2",
        "cospar_id": "2018-004E",
        "launch_year": 2018,
        "country": "UK",
        "name": "SSTL Carbonite-2",
        "source": "Surrey Satellite Technology Ltd / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-Carbonite-2",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 505.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 1.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 100.0, "dry_mass_kg": 95.0, "avg_power_w": None, "bus_dims_mm": [600, 600, 1000]},
    },
    {
        "id": "SSTL-NOVASAR1",
        "cospar_id": "2018-071B",
        "launch_year": 2018,
        "country": "UK",
        "name": "SSTL NovaSAR-1",
        "source": "SSTL / UKSA / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-NovaSAR-1",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 580.0,
            "ltan_hours": 10.5,
            "lifetime_years": 7.0,
            "target_resolution_m": 1.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 500.0,
        },
        "truth": {"wet_mass_kg": 430.0, "dry_mass_kg": 400.0, "avg_power_w": None, "bus_dims_mm": None},
    },
    {
        "id": "HAWKEYE-360",
        "cospar_id": "2018-099D",
        "launch_year": 2018,
        "country": "US",
        "name": "HawkEye 360 Cluster RF Microsat",
        "source": "HawkEye 360 / UTIAS SFL / GCAT",
        "data_sources": ["FCC", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-HawkEye-360",
            "mission_type": "comms",
            "orbit_type": "SSO",
            "altitude_km": 575.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 5.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 30.0,
        },
        "truth": {"wet_mass_kg": 15.0, "dry_mass_kg": 14.5, "avg_power_w": None, "bus_dims_mm": [200, 200, 400]},
    },
    {
        "id": "SPIRE-LEMUR2",
        "cospar_id": "2019-018W",
        "launch_year": 2019,
        "country": "US",
        "name": "Spire Lemur-2 (3U)",
        "source": "Spire Global / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-Lemur-2",
            "mission_type": "comms",
            "orbit_type": "SSO",
            "altitude_km": 500.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 5.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 30.0,
        },
        "truth": {"wet_mass_kg": 4.6, "dry_mass_kg": 4.6, "avg_power_w": 8.0, "bus_dims_mm": [100, 100, 340]},
    },
    {
        "id": "PLANET-SUPERDOVE",
        "cospar_id": "2020-001M",
        "launch_year": 2020,
        "country": "US",
        "name": "Planet SuperDove (Flock 4, 3U)",
        "source": "Planet Labs / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-SuperDove",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 500.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 3.7,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 30.0,
        },
        "truth": {"wet_mass_kg": 5.8, "dry_mass_kg": 5.8, "avg_power_w": 10.0, "bus_dims_mm": [100, 100, 340]},
    },
    {
        "id": "CAPELLA-WHITNEY",
        "cospar_id": "2020-060A",
        "launch_year": 2020,
        "country": "US",
        "name": "Capella Whitney (Capella-2)",
        "source": "Capella Space / FCC Public Filings / GCAT",
        "data_sources": ["FCC", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-Capella-Whitney",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 525.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 0.5,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 107.0, "dry_mass_kg": None, "avg_power_w": 150.0, "bus_dims_mm": [700, 700, 1000]},
    },
    {
        "id": "SYN-STRIX-ALPHA",
        "cospar_id": "2020-096A",
        "launch_year": 2020,
        "country": "JP",
        "name": "Synspective StriX-alpha",
        "source": "Synspective / JAXA / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-StriX-Alpha",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 560.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 1.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 100.0, "dry_mass_kg": None, "avg_power_w": None, "bus_dims_mm": [700, 700, 750]},
    },
    {
        "id": "KEPLER-GEN1",
        "cospar_id": "2021-006U",
        "launch_year": 2021,
        "country": "CA",
        "name": "Kepler Gen-1 Ku-band IoT (6U)",
        "source": "Kepler Communications / FCC Filings / GCAT",
        "data_sources": ["FCC", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-Kepler-Gen1",
            "mission_type": "comms",
            "orbit_type": "SSO",
            "altitude_km": 575.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 5.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 30.0,
        },
        "truth": {"wet_mass_kg": 12.0, "dry_mass_kg": 12.0, "avg_power_w": 20.0, "bus_dims_mm": [100, 200, 340]},
    },
    {
        "id": "BLACKSKY-GLOBAL",
        "cospar_id": "2021-106A",
        "launch_year": 2021,
        "country": "US",
        "name": "BlackSky Global Gen-2",
        "source": "BlackSky / LeoStella / FCC Filings / GCAT",
        "data_sources": ["FCC", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-BlackSky-G2",
            "mission_type": "eo_optical",
            "orbit_type": "LEO",
            "altitude_km": 450.0,
            "inclination_deg": 53.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 1.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 56.0, "dry_mass_kg": 52.0, "avg_power_w": None, "bus_dims_mm": [450, 550, 800]},
    },
    {
        "id": "ICEYE-X",
        "cospar_id": "2022-002N",
        "launch_year": 2022,
        "country": "FI",
        "name": "ICEYE-X Gen-2/3 Commercial SAR",
        "source": "ICEYE / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-ICEYE-X",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 570.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 1.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 92.0, "dry_mass_kg": 85.0, "avg_power_w": None, "bus_dims_mm": [700, 600, 850]},
    },
    {
        "id": "SATELLOGIC-NEWSAT",
        "cospar_id": "2022-033U",
        "launch_year": 2022,
        "country": "AR",
        "name": "Satellogic NewSat Mark IV",
        "source": "Satellogic / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT", "UCS"],
        "mission": {
            "mission_name": "Bench-NewSat-Mk4",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 475.0,
            "ltan_hours": 10.5,
            "lifetime_years": 3.0,
            "target_resolution_m": 0.7,
            "onboard_ai": True,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 41.0, "dry_mass_kg": 38.5, "avg_power_w": None, "bus_dims_mm": [510, 570, 820]},
    },
    {
        "id": "UMBRA-SAR",
        "cospar_id": "2023-001AD",
        "launch_year": 2023,
        "country": "US",
        "name": "Umbra-05 Commercial SAR",
        "source": "Umbra Space / FCC Public Filings / GCAT",
        "data_sources": ["FCC", "GCAT"],
        "mission": {
            "mission_name": "Bench-Umbra-05",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 528.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 0.5,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 65.0, "dry_mass_kg": 60.0, "avg_power_w": None, "bus_dims_mm": None},
    },
    {
        "id": "VARDA-W1",
        "cospar_id": "2023-084AF",
        "launch_year": 2023,
        "country": "US",
        "name": "Varda W-1 (Winnebago-1)",
        "source": "Varda Space / Rocket Lab Photon FCC Filings / GCAT",
        "data_sources": ["FCC", "GCAT"],
        "mission": {
            "mission_name": "Bench-Varda-W1",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 510.0,
            "ltan_hours": 10.5,
            "lifetime_years": 1.0,
            "target_resolution_m": 2.0,
            "onboard_ai": False,
            "sample_return": True,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 140.0, "dry_mass_kg": None, "avg_power_w": None, "bus_dims_mm": [700, 700, 900]},
    },
    {
        "id": "IQPS-SAR",
        "cospar_id": "2023-084T",
        "launch_year": 2023,
        "country": "JP",
        "name": "iQPS QPS-SAR-6 (Amaterasu-III)",
        "source": "iQPS Inc. Public Specs / eoPortal / GCAT",
        "data_sources": ["eoPortal", "GCAT"],
        "mission": {
            "mission_name": "Bench-QPS-SAR-6",
            "mission_type": "sar",
            "orbit_type": "SSO",
            "altitude_km": 575.0,
            "ltan_hours": 10.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 0.7,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 100.0, "dry_mass_kg": None, "avg_power_w": None, "bus_dims_mm": None},
    },
    {
        "id": "CNES-MICROCARB",
        "cospar_id": "2025-158A",
        "launch_year": 2025,
        "country": "FR",
        "name": "CNES MicroCarb",
        "source": "CNES / UKSA / eoPortal / WMO OSCAR",
        "data_sources": ["eoPortal", "WMO-OSCAR"],
        "mission": {
            "mission_name": "Bench-MicroCarb",
            "mission_type": "eo_optical",
            "orbit_type": "SSO",
            "altitude_km": 650.0,
            "ltan_hours": 13.5,
            "lifetime_years": 5.0,
            "target_resolution_m": 2.0,
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": 250.0,
        },
        "truth": {"wet_mass_kg": 180.0, "dry_mass_kg": 170.0, "avg_power_w": 150.0, "bus_dims_mm": None},
    },
]

# Known non-SAR / mismatched radar payloads to exclude from commercial SAR imaging stratum
NON_SAR_EXCLUDES = {
    "cygfm", "cygnss", "icon", "tomorrow-r", "raincube", "cloudsat", "calipso",
    "grace", "gpm", "swot", "jason", "sentinel-6", "cryosat",
}

# Curated resolution hints (meters GSD) for well-known public EO / SAR families
# where primary public mission documents publish nominal nadir/spotlight GSD.
KNOWN_RESOLUTION_HINTS: List[Tuple[str, float]] = [
    ("deimos 2", 0.75),
    ("dubaisat-2", 1.0),
    ("kazeosat-2", 6.5),
    ("kanopus", 2.1),
    ("bka 2", 2.1),
    ("x-sat", 10.0),
    ("eros b", 0.7),
    ("beijing", 4.0),
    ("jilin", 0.75),
    ("taijing-4", 1.0),
    ("taijing-2", 1.0),
    ("taijing-1", 0.5),
    ("wuhan-1", 0.5),
    ("formosat-8", 1.0),
    ("methanesat", 2.0),
    ("haishao", 1.0),
    ("haisi", 1.0),
    ("chaohu", 1.0),
    ("fucheng", 1.0),
    ("hongtu", 1.0),
    ("tianyi-41", 1.0),
    ("haiwangxing", 1.0),
    ("ds-sar", 1.0),
    ("neusar", 1.0),
    ("strix", 1.0),
    ("capella", 0.5),
    ("iceye", 1.0),
    ("umbra", 0.5),
    ("carbsar", 1.0),
    ("eycore", 1.0),
    ("etihad-sat", 1.0),
    ("ofeq", 0.5),
    ("pleiades", 0.5),
    ("rapideye", 5.0),
    ("skysat", 0.65),
    ("planetscope", 3.7),
    ("flock", 3.7),
    ("dove", 3.7),
    ("ghgsat", 2.0),
    ("prisma", 5.0),
    ("enmap", 5.0),
    ("skybee", 1.0),
    ("drishti", 1.0),
    ("garai", 1.0),
    ("firefly", 1.0),
    ("balkan", 1.5),
    ("lantan", 1.5),
    ("xingjiyuan", 1.0),
]


def _download_file(url: str, dest: Path) -> None:
    print(f"Downloading {url} -> {dest} ...", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "SatDesign-Bench/0.2.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        dest.write_bytes(resp.read())
    print(f"  saved {dest.stat().st_size:,} bytes", flush=True)


def _download_wmo(dest: Path) -> None:
    def fetch_page(page: int):
        url = f"{WMO_API_BASE}?page={page}"
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "SatDesign-Bench/0.2.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return page, int(data["page"]["totalPages"]), data.get("_embedded", {}).get("satellites", [])
            except Exception:
                if attempt == 2:
                    return page, 36, []

    _, total_pages, p1 = fetch_page(1)
    by_page = {1: p1}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for f in as_completed([ex.submit(fetch_page, p) for p in range(2, total_pages + 1)]):
            pg, _, batch = f.result()
            by_page[pg] = batch
    sats: List[Dict[str, Any]] = []
    for pg in range(1, total_pages + 1):
        sats.extend(by_page.get(pg, []))
    dest.write_text(json.dumps(sats, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(sats)} WMO OSCAR satellites -> {dest}", flush=True)


def _parse_gcat(path: Path) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        header: Optional[List[str]] = None
        for line in f:
            if line.startswith("#"):
                if header is None and "\t" in line:
                    header = [c.strip().lstrip("#") for c in line.rstrip("\n").split("\t")]
                continue
            parts = [c.strip() for c in line.rstrip("\n").split("\t")]
            if header and len(parts) >= len(header):
                rows.append(dict(zip(header, parts)))
    return rows


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).replace(",", "").strip()
    if not s or s == "-":
        return None
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)", s)
    return float(m.group(1)) if m else None


def _norm_name(name: str) -> str:
    s = name.lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _parse_wmo_ect_hours(ect: Optional[str]) -> Optional[float]:
    if not ect:
        return None
    m = re.search(r"(\d{1,2}):(\d{2})", str(ect))
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return round(hh + mm / 60.0, 2)
    return None


def _parse_wmo_year(date_str: Optional[str]) -> Optional[int]:
    if not date_str:
        return None
    m = re.search(r"(19|20)\d{2}", str(date_str))
    return int(m.group(0)) if m else None


def _classify_mass_class(wet_kg: float) -> Optional[str]:
    if 3.5 <= wet_kg <= 20.0:
        return "cubesat_lt20kg"
    if 30.0 <= wet_kg <= 250.0:
        return "microsat_30_250kg"
    if 250.0 < wet_kg <= 500.0:
        return "smallsat_250_500kg"
    return None


def _mass_cap_for_class(mass_class: str) -> float:
    return {
        "cubesat_lt20kg": 30.0,
        "microsat_30_250kg": 250.0,
        "smallsat_250_500kg": 500.0,
    }[mass_class]


def _slug_id(prefix: str, cospar: str, name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").upper()[:22]
    c_clean = re.sub(r"[^A-Za-z0-9]+", "", cospar).upper()
    return f"{prefix}-{clean}-{c_clean}" if c_clean else f"{prefix}-{clean}"


def _infer_resolution_m(name: str, mtype: str, mass_class: str) -> float:
    if mtype == "comms":
        return 5.0
    low = name.lower()
    for token, gsd in KNOWN_RESOLUTION_HINTS:
        if token in low:
            return gsd
    if mtype == "sar":
        return 1.0
    # Nominal commercial optical EO GSD by spacecraft class
    if mass_class == "cubesat_lt20kg":
        return 3.5
    if mass_class == "smallsat_250_500kg":
        return 0.75
    return 1.0


def _infer_lifetime_years(
    ucs_life: Optional[float],
    wmo_launch_yr: Optional[int],
    wmo_eol_yr: Optional[int],
    mass_class: str,
) -> float:
    if ucs_life is not None and 1.0 <= ucs_life <= 15.0:
        return round(ucs_life, 1)
    # Only trust WMO (EoL - launch_year) when >= 3 yr so early on-orbit anomalies
    # (e.g., MethaneSAT 1-yr loss of contact) are not mistaken for design lifetime.
    if wmo_launch_yr and wmo_eol_yr and 3 <= (wmo_eol_yr - wmo_launch_yr) <= 15:
        return float(wmo_eol_yr - wmo_launch_yr)
    if mass_class == "cubesat_lt20kg":
        return 3.0
    if mass_class == "smallsat_250_500kg":
        return 5.0
    return 4.0


def build_dataset(cache_dir: Path) -> Dict[str, Any]:
    sat_rows = _parse_gcat(cache_dir / "satcat.tsv")
    psat_rows = _parse_gcat(cache_dir / "psatcat.tsv")
    sat_by_jcat = {r["JCAT"]: r for r in sat_rows}

    ucs_by_cospar: Dict[str, Dict[str, str]] = {}
    with (cache_dir / "ucs_satellites.txt").open("r", encoding="latin-1", errors="replace") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            clean = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in row.items() if k}
            c = clean.get("COSPAR Number", "")
            if c:
                ucs_by_cospar[c] = clean

    wmo_by_norm: Dict[str, Dict[str, Any]] = {}
    wmo_path = cache_dir / "wmo_all_satellites.json"
    if wmo_path.is_file():
        for ws in json.loads(wmo_path.read_text(encoding="utf-8")):
            for key_field in ("acronym", "fullname", "slug"):
                val = ws.get(key_field)
                if val:
                    n = _norm_name(str(val))
                    if len(n) >= 4 and n not in wmo_by_norm:
                        wmo_by_norm[n] = ws

    # Start with curated v0.1.0 anchors (assigned strictly by temporal cutoff <=2021 dev, >=2022 held_out)
    selected: List[Dict[str, Any]] = []
    quota_counts: Counter[Tuple[str, str, str]] = Counter()
    used_cospars: set[str] = set()
    used_family_keys: set[Tuple[str, str]] = set()

    for anc in V01_ANCHORS:
        entry = json.loads(json.dumps(anc))
        yr = int(entry["launch_year"])
        split = "dev" if yr <= 2021 else "held_out"
        mc = _classify_mass_class(float(entry["truth"]["wet_mass_kg"]))
        assert mc is not None
        entry["split"] = split
        entry["mass_class"] = mc
        selected.append(entry)
        mtype = entry["mission"]["mission_type"]
        quota_counts[(split, mtype, mc)] += 1
        if entry.get("cospar_id"):
            used_cospars.add(entry["cospar_id"])
        # Reserve family token so GCAT expansion doesn't duplicate anchor constellations
        base_tok = _norm_name(entry["name"]).split()[0]
        used_family_keys.add((base_tok, mtype))
        for extra_tok in (
            "skysat", "capella", "iceye", "umbra", "strix", "qps", "lemur", "dove",
            "flock", "superdove", "kepler", "blacksky", "newsat", "nusat", "proba",
            "carbonite", "novasar", "hawkeye", "microcarb", "varda",
        ):
            if extra_tok in entry["name"].lower() or (extra_tok == "nusat" and "newsat" in entry["name"].lower()):
                used_family_keys.add((extra_tok, mtype))

    # Build scored candidate pool from GCAT + UCS + WMO OSCAR
    candidates: List[Dict[str, Any]] = []
    for p in psat_rows:
        s = sat_by_jcat.get(p["JCAT"])
        if not s:
            continue
        # Require confirmed (non-estimated) wet mass
        if s.get("MassFlag", "") != "":
            continue
        wet = _to_float(s.get("Mass"))
        if wet is None:
            continue
        mc = _classify_mass_class(wet)
        if mc is None:
            continue

        peri = _to_float(s.get("Perigee"))
        apo = _to_float(s.get("Apogee"))
        inc = _to_float(s.get("Inc"))
        if peri is None or apo is None or inc is None:
            continue
        alt = round((peri + apo) / 2.0, 1)
        if not (320.0 <= alt <= 1250.0) or abs(apo - peri) > 120.0:
            continue

        ldate = p.get("LDate", "")
        if len(ldate) < 4 or not ldate[:4].isdigit():
            continue
        year = int(ldate[:4])
        if year < 2010 or year > 2026:
            continue

        cospar = p.get("Piece", "")
        if not cospar or cospar in used_cospars:
            continue

        cat = p.get("Category", "").strip().upper()
        if "?" in cat or not cat:
            continue

        name = p.get("Name", "").strip().lstrip("'")
        if not name or name == "-" or len(name) < 3 or name.startswith("["):
            continue
        low_name = name.lower()
        if any(bad in low_name for bad in NON_SAR_EXCLUDES):
            continue

        ucs = ucs_by_cospar.get(cospar, {})
        det = ucs.get("Detailed Purpose", "").lower()

        if cat == "IMG-R":
            mtype = "sar"
        elif cat in ("IMG", "IMG/SCI", "EOSCI") or ("optical" in det and "IMG" in cat):
            mtype = "eo_optical"
        elif cat in ("COM", "NAV/COM", "COM/NAV"):
            mtype = "comms"
        else:
            continue

        # Exclude classified defense-only payloads across all mission types
        if p.get("Class", "").strip() == "D":
            continue

        # Prefer UCS operational orbit altitude over GCAT launch-day parking orbit
        # (especially important for electric-propulsion orbit-raising constellations like OneWeb/Starlink).
        u_peri = _to_float(ucs.get("Perigee (km)"))
        u_apo = _to_float(ucs.get("Apogee (km)"))
        if u_peri is not None and u_apo is not None and 320.0 <= (u_peri + u_apo) / 2.0 <= 1300.0:
            alt = round((u_peri + u_apo) / 2.0, 1)

        # Match WMO OSCAR only for EO/SAR missions AND verify launch year within +-1 yr
        wmo = None
        if mtype in ("eo_optical", "sar"):
            cand_wmo = wmo_by_norm.get(_norm_name(name))
            if not cand_wmo and p.get("Program", "") not in ("", "-"):
                cand_wmo = wmo_by_norm.get(_norm_name(p["Program"]))
            if cand_wmo:
                wmo_yr = _parse_wmo_year(cand_wmo.get("launch_date"))
                if wmo_yr is None or abs(wmo_yr - year) <= 1:
                    wmo = cand_wmo

        # Genuine dry mass check: reject GCAT placeholder DryMass == Mass (except passive CubeSats < 15 kg)
        u_dry = _to_float(ucs.get("Dry Mass (kg.)"))
        g_dry = _to_float(s.get("DryMass")) if s.get("DryFlag", "") == "" else None
        dry: Optional[float] = None
        if u_dry is not None and 0.60 * wet <= u_dry <= wet:
            if u_dry < wet or wet < 15.0:
                dry = round(u_dry, 2)
        elif g_dry is not None and 0.60 * wet <= g_dry < wet:
            dry = round(g_dry, 2)
        elif wet < 15.0 and g_dry == wet:
            dry = round(g_dry, 2)

        power_w = _to_float(ucs.get("Power (watts)"))
        if power_w is not None and (power_w < 2.0 or power_w > 5000.0):
            power_w = None
        ucs_life = _to_float(ucs.get("Expected Lifetime (yrs.)"))
        wmo_l_yr = _parse_wmo_year(wmo.get("launch_date")) if wmo else None
        wmo_eol_yr = _parse_wmo_year(wmo.get("EoL")) if wmo else None
        life_yr = _infer_lifetime_years(ucs_life, wmo_l_yr, wmo_eol_yr, mc)

        # Bus dimensions from GCAT Length / Diameter (meters -> mm) when both are non-estimated
        l_m = _to_float(s.get("Length")) if s.get("LFlag", "") == "" else None
        d_m = _to_float(s.get("Diameter")) if s.get("DFlag", "") == "" else None
        bus_dims_mm = None
        if l_m and d_m and 0.08 <= l_m <= 4.0 and 0.08 <= d_m <= 4.0:
            bus_dims_mm = [int(round(d_m * 1000)), int(round(d_m * 1000)), int(round(l_m * 1000))]

        op_orbit = s.get("OpOrbit", "")
        is_sso = ("/S" in op_orbit) or (96.0 <= inc <= 101.0)
        ltan = _parse_wmo_ect_hours(wmo.get("ECT")) if (wmo and is_sso) else None
        if ltan is None:
            ltan = 10.5

        sources = ["GCAT"]
        if ucs:
            sources.append("UCS")
        if wmo:
            sources.append("WMO-OSCAR")

        # Richness score prioritizes multi-source verified records with real Power/Dry/Life/Dims
        richness = (
            (5 if power_w is not None else 0)
            + (3 if dry is not None else 0)
            + (3 if ucs_life is not None else 0)
            + (2 if wmo is not None else 0)
            + (1 if bus_dims_mm is not None else 0)
            + (1 if any(tok in low_name for tok, _ in KNOWN_RESOLUTION_HINTS) else 0)
        )

        prog = p.get("Program", "").strip()
        fam_raw = prog if prog not in ("", "-") else re.sub(r"[\s\-_]*(\d+[A-Z]?|FM\d+|M\d+|X\d+)$", "", name)
        fam_tok = (_norm_name(fam_raw).split() or [_norm_name(name)])[0]

        split = "dev" if year <= 2021 else "held_out"
        state = s.get("State", "").strip() or "INTL"
        owner = s.get("Owner", "").strip()

        mission_obj: Dict[str, Any] = {
            "mission_name": f"Bench-{re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-')[:24]}",
            "mission_type": mtype,
            "orbit_type": "SSO" if is_sso else "LEO",
            "altitude_km": alt,
            "ltan_hours": ltan,
            "lifetime_years": life_yr,
            "target_resolution_m": _infer_resolution_m(name, mtype, mc),
            "onboard_ai": False,
            "sample_return": False,
            "max_wet_mass_kg": _mass_cap_for_class(mc),
        }
        if not is_sso:
            mission_obj["inclination_deg"] = round(inc, 2)

        src_label = " / ".join(sources) + (f" ({owner})" if owner and owner != "-" else "")

        id_prefix = {"eo_optical": "EO", "sar": "SAR", "comms": "COM"}[mtype]
        candidates.append(
            {
                "_richness": richness,
                "_fam_tok": fam_tok,
                "_name_tok": (_norm_name(name).split() or [fam_tok])[0],
                "_year": year,
                "id": _slug_id(id_prefix, cospar, name),
                "cospar_id": cospar,
                "launch_year": year,
                "split": split,
                "mass_class": mc,
                "country": state,
                "name": name,
                "source": src_label,
                "data_sources": sources,
                "mission": mission_obj,
                "truth": {
                    "wet_mass_kg": round(wet, 2),
                    "dry_mass_kg": dry,
                    "avg_power_w": round(power_w, 1) if power_w is not None else None,
                    "bus_dims_mm": bus_dims_mm,
                },
            }
        )

    # Sort deterministically: highest metadata richness -> newest launch year -> COSPAR ID
    candidates.sort(key=lambda r: (-r["_richness"], -r["_year"], r["cospar_id"]))

    # Stratified fill with per-country diversity cap inside each stratum
    country_stratum_counts: Counter[Tuple[str, str, str, str]] = Counter()
    for c in candidates:
        stratum = (c["split"], c["mission"]["mission_type"], c["mass_class"])
        quota = STRATA_QUOTAS.get(stratum, 0)
        if quota_counts[stratum] >= quota:
            continue
        fam_key = (c["_fam_tok"], c["mission"]["mission_type"])
        name_key = (c["_name_tok"], c["mission"]["mission_type"])
        if fam_key in used_family_keys or name_key in used_family_keys:
            continue
        # Soft diversity guard: avoid filling an entire stratum from one country when others exist
        if country_stratum_counts[(*stratum, c["country"])] >= max(3, quota // 2):
            continue

        used_family_keys.add(fam_key)
        used_family_keys.add(name_key)
        used_cospars.add(c["cospar_id"])
        quota_counts[stratum] += 1
        country_stratum_counts[(*stratum, c["country"])] += 1

        entry = {k: v for k, v in c.items() if not k.startswith("_")}
        selected.append(entry)

    # Second pass without country cap if any stratum still below quota
    for c in candidates:
        stratum = (c["split"], c["mission"]["mission_type"], c["mass_class"])
        quota = STRATA_QUOTAS.get(stratum, 0)
        if quota_counts[stratum] >= quota:
            continue
        fam_key = (c["_fam_tok"], c["mission"]["mission_type"])
        name_key = (c["_name_tok"], c["mission"]["mission_type"])
        if fam_key in used_family_keys or name_key in used_family_keys or c["cospar_id"] in used_cospars:
            continue
        used_family_keys.add(fam_key)
        used_family_keys.add(name_key)
        used_cospars.add(c["cospar_id"])
        quota_counts[stratum] += 1
        entry = {k: v for k, v in c.items() if not k.startswith("_")}
        selected.append(entry)

    # Sort final dataset cleanly by (split, launch_year, id)
    selected.sort(key=lambda m: (0 if m["split"] == "dev" else 1, m["launch_year"], m["id"]))

    return {
        "suite": "SatDesign-Bench L2 Real-Flight Calibration Dataset",
        "version": "0.2.0",
        "protocol_note": (
            "Strictly partitioned by temporal launch cutoff: launch_year <= 2021 -> dev "
            "(historical calibration allowed), launch_year >= 2022 -> held_out (blind evaluation only, "
            "no parameter tuning). Every spacecraft family appears at most once per generation. "
            "Null truth fields indicate parameters not independently verified in primary filings "
            "(GCAT placeholder DryMass == Mass values are explicitly excluded)."
        ),
        "sources": [
            "GCAT (Jonathan McDowell's General Catalog of Artificial Space Objects, satcat.tsv & psatcat.tsv)",
            "UCS Satellite Database (Union of Concerned Scientists)",
            "WMO OSCAR/Space REST API v1 (World Meteorological Organization)",
            "ESA eoPortal / FCC Public Technical Filings / SMAD 3rd Ed.",
        ],
        "summary": {
            "total_missions": len(selected),
            "dev_count": sum(1 for m in selected if m["split"] == "dev"),
            "held_out_count": sum(1 for m in selected if m["split"] == "held_out"),
            "by_mission_type": dict(Counter(m["mission"]["mission_type"] for m in selected)),
            "by_mass_class": dict(Counter(m["mass_class"] for m in selected)),
            "with_verified_dry_mass": sum(1 for m in selected if m["truth"]["dry_mass_kg"] is not None),
            "with_verified_power_w": sum(1 for m in selected if m["truth"]["avg_power_w"] is not None),
            "with_verified_bus_dims": sum(1 for m in selected if m["truth"]["bus_dims_mm"] is not None),
        },
        "missions": selected,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build SatDesign-Bench v0.2.0 real-flight dataset.")
    ap.add_argument("--cache-dir", required=True, help="Directory holding raw GCAT/UCS/WMO files")
    ap.add_argument("--download", action="store_true", help="Download fresh raw catalogs before building")
    ap.add_argument("--out", default=str(OUT_PATH), help="Output JSON path")
    args = ap.parse_args()

    cache = Path(args.cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    if args.download:
        _download_file(GCAT_SATCAT_URL, cache / "satcat.tsv")
        _download_file(GCAT_PSATCAT_URL, cache / "psatcat.tsv")
        _download_file(UCS_TXT_URL, cache / "ucs_satellites.txt")
        _download_wmo(cache / "wmo_all_satellites.json")

    dataset = build_dataset(cache)
    out = Path(args.out)
    out.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({dataset['summary']['total_missions']} missions)")
    print(json.dumps(dataset["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
