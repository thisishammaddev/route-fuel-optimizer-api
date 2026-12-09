#!/usr/bin/env python
"""Offline build step: turn the raw fuel-price CSV into data/stations.json.

The assessment CSV (data/fuel-prices.csv) has NO coordinates — only city and
state. Coordinates are resolved ONCE here, never at request time:

  1. Unique (City, State) pairs are geocoded a single time. The bulk were
     matched against the free GeoNames populated-places dump
     (download.geonames.org/export/dump/US.zip); the remainder were geocoded
     with Nominatim (OpenStreetMap), paced at ~1 request/second.
  2. Results are cached in data/city_coords.json (committed to the repo), so
     re-running this script needs no network at all.
  3. Duplicate CSV rows are removed and the final station list, with
     coordinates and prices, is written to data/stations.json, which the
     Django app loads into memory at startup.

Usage:
    python scripts/build_stations.py            # uses the committed cache
    python scripts/build_stations.py --geocode  # refresh missing cache entries
                                                # via Nominatim (slow, ~1.1s/city)
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(BASE, "data", "fuel-prices.csv")
CACHE_PATH = os.path.join(BASE, "data", "city_coords.json")
OUT_PATH = os.path.join(BASE, "data", "stations.json")


def load_cache():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH) as fh:
            return json.load(fh)
    return {}


def geocode_missing(cache, rows):
    missing = sorted({(r["City"].strip(), r["State"].strip()) for r in rows}
                     - {tuple(k.split("|")) for k in cache})
    print(f"Geocoding {len(missing)} new cities via Nominatim...")
    for city, state in missing:
        q = urllib.parse.quote(f"{city}, {state}")
        url = (f"https://nominatim.openstreetmap.org/search?q={q}"
               "&format=json&limit=1&countrycodes=us,ca")
        req = urllib.request.Request(
            url, headers={"User-Agent": "route-fuel-optimizer/1.0 (assessment setup)"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.load(resp)
            if data:
                cache[f"{city}|{state}"] = [float(data[0]["lat"]), float(data[0]["lon"])]
        except Exception as exc:  # noqa: BLE001 - keep going, city is skipped later
            print(f"  ! {city}, {state}: {exc}")
        time.sleep(1.1)  # Nominatim usage policy: max ~1 req/s
    with open(CACHE_PATH, "w") as fh:
        json.dump(cache, fh)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--geocode", action="store_true",
                        help="fill missing city coordinates via Nominatim first")
    args = parser.parse_args()

    with open(CSV_PATH, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    print(f"CSV rows: {len(rows)}")

    cache = load_cache()
    if args.geocode:
        geocode_missing(cache, rows)

    stations = []
    seen = set()
    skipped = 0
    for r in rows:
        city, state = r["City"].strip(), r["State"].strip()
        # Dedupe: the CSV contains exact and near duplicates (same site listed
        # under slightly different names). Key on address + city + price.
        key = (r["Address"].strip().lower(), city.lower(), state,
               r["Truckstop Name"].strip().lower(), r["Retail Price"])
        if key in seen:
            continue
        seen.add(key)
        coords = cache.get(f"{city}|{state}")
        if coords is None:
            skipped += 1
            continue
        stations.append({
            "name": r["Truckstop Name"].strip(),
            "address": r["Address"].strip(),
            "city": city,
            "state": state,
            "price": round(float(r["Retail Price"]), 4),
            "lat": coords[0],
            "lon": coords[1],
        })

    with open(OUT_PATH, "w") as fh:
        json.dump(stations, fh)
    print(f"Stations written: {len(stations)} "
          f"(duplicates removed: {len(rows) - len(seen)}, "
          f"skipped, city not geocoded: {skipped})")


if __name__ == "__main__":
    sys.exit(main())
