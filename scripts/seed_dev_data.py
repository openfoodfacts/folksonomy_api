"""Populate a local development database with synthetic sample data."""

import argparse
import asyncio

from folksonomy import db, models, settings


SAMPLE_DATA = [
    {"product": "1000000000001", "k": "color", "v": "red"},
    {"product": "1000000000001", "k": "material", "v": "plastic"},
    {"product": "1000000000001", "k": "packaging", "v": "bottle"},
    {"product": "1000000000002", "k": "color", "v": "green"},
    {"product": "1000000000002", "k": "material", "v": "glass"},
    {"product": "1000000000003", "k": "nutrition:grade", "v": "a"},
]


async def seed_database():
    """Insert sample records without overwriting existing records."""

    if settings.ENVIRONMENT != "development":
        raise RuntimeError("Refusing to seed: ENVIRONMENT must be 'development'.")

    inserted = 0
    skipped = 0

    try:
        async with db.transaction():
            for sample in SAMPLE_DATA:
                product_tag = models.ProductTag(
                    **sample,
                    owner="",
                    version=1,
                    editor="dev-seed",
                    comment="Synthetic development sample data",
                )

                query, params = db.create_product_tag_req(product_tag)
                query += " ON CONFLICT (product, owner, k) DO NOTHING"

                cursor, _ = await db.db_exec(query, params)

                if cursor.rowcount:
                    inserted += 1
                else:
                    skipped += 1
    finally:
        await db.terminate()

    print("Sample data seeding completed.")
    print(f"Inserted: {inserted}")
    print(f"Skipped (already existing): {skipped}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm insertion of synthetic sample data into the configured database.",
    )
    args = parser.parse_args()

    if not args.confirm:
        parser.error("Pass --confirm to insert development sample data.")

    asyncio.run(seed_database())


if __name__ == "__main__":
    main()
