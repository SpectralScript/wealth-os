#!/usr/bin/env python3
"""生成 G8 旧数据模块只读冻结 bundle。"""

from __future__ import annotations

import argparse
from pathlib import Path

import sqlalchemy as sa

from scripts.data_cutover import LegacyBundleExporter


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()

    engine = sa.create_engine(arguments.database_url)
    with engine.connect() as connection:
        bundle = LegacyBundleExporter(
            connection=connection,
            inventory_path=arguments.inventory,
            output_root=arguments.output,
        ).export()
    print(bundle.manifest.manifest_hash)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
