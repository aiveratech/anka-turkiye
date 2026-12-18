"""Command-line converter for MOD35_L2 HDF4 granules."""
from __future__ import annotations

import argparse
import json
import sys

from modis_hdf4 import ModisHdfError, convert_hdf4_to_geojson


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert a Terra MODIS MOD35_L2 HDF4 granule to native 5-km GeoJSON points."
    )
    parser.add_argument("input_hdf4", help="Path to the local MOD35_L2 HDF4 file")
    parser.add_argument("output_geojson", help="Destination GeoJSON file")
    args = parser.parse_args(argv)
    try:
        result = convert_hdf4_to_geojson(args.input_hdf4, args.output_geojson)
    except (ModisHdfError, OSError, ValueError) as exc:
        print(f"ANKA MODIS conversion failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
