"""Copy existing StartupCompass records from SQLite to an empty PostgreSQL database."""

import argparse
from pathlib import Path
import os
import sys

from sqlalchemy import MetaData, create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv


def _table_name_for_sequence(table):
    schema = table.schema or "public"
    return f'"{schema}"."{table.name}"'


def migrate(source_path):
    load_dotenv(dotenv_path=Path(__file__).with_name(".env"), override=False)
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("Set DATABASE_URL to the empty PostgreSQL destination database.")
    if not database_url.startswith(("postgres://", "postgresql://", "postgresql+")):
        raise ValueError("DATABASE_URL must point to PostgreSQL for this migration.")

    source_path = Path(source_path).expanduser().resolve()
    if not source_path.is_file():
        raise ValueError(f"SQLite source file does not exist: {source_path}")

    import app as application

    target_engine = application.db.engine
    if target_engine.dialect.name != "postgresql":
        raise ValueError("The application is not configured with a PostgreSQL DATABASE_URL.")

    source_engine = create_engine(f"sqlite:///{source_path.as_posix()}")
    source_metadata = MetaData()
    try:
        source_metadata.reflect(bind=source_engine)
        source_tables = source_metadata.tables
        target_tables = application.db.metadata.sorted_tables

        copied_counts = {}
        with source_engine.connect() as source_connection:
            with target_engine.begin() as target_connection:
                for target_table in target_tables:
                    if target_connection.execute(
                        select(text("1"))
                        .select_from(target_table)
                        .limit(1)
                    ).first():
                        raise ValueError(
                            "Destination database is not empty. Migration stopped without copying data."
                        )

                for target_table in target_tables:
                    source_table = source_tables.get(target_table.name)
                    if source_table is None:
                        continue

                    target_column_names = {
                        column.name for column in target_table.columns
                    }
                    source_columns = [
                        column
                        for column in source_table.columns
                        if column.name in target_column_names
                    ]
                    if not source_columns:
                        continue

                    result = source_connection.execute(select(*source_columns))
                    copied = 0
                    while batch := result.mappings().fetchmany(500):
                        records = [
                            {key: row[key] for key in row.keys()}
                            for row in batch
                        ]
                        target_connection.execute(target_table.insert(), records)
                        copied += len(records)
                    copied_counts[target_table.name] = copied

                for target_table in target_tables:
                    for column in target_table.primary_key.columns:
                        if column.name != "id":
                            continue
                        quoted_table = target_engine.dialect.identifier_preparer.quote(
                            target_table.name
                        )
                        quoted_column = target_engine.dialect.identifier_preparer.quote(
                            column.name
                        )
                        sequence_name = target_connection.execute(
                            text(
                                "SELECT pg_get_serial_sequence(:table_name, :column_name)"
                            ),
                            {
                                "table_name": _table_name_for_sequence(target_table),
                                "column_name": column.name,
                            },
                        ).scalar()
                        if sequence_name:
                            target_connection.execute(
                                text(
                                    "SELECT setval(CAST(:sequence_name AS regclass), "
                                    f"COALESCE(MAX({quoted_column}), 1), "
                                    f"MAX({quoted_column}) IS NOT NULL) "
                                    f"FROM {quoted_table}"
                                ),
                                {"sequence_name": sequence_name},
                            )

        return copied_counts
    finally:
        source_engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sqlite_file",
        help="Path to a verified backup copy of startupcompass.db.",
    )
    parser.add_argument(
        "--confirm-empty-destination",
        action="store_true",
        help="Confirm that the PostgreSQL destination should be empty before copying.",
    )
    arguments = parser.parse_args()
    if not arguments.confirm_empty_destination:
        parser.error("Pass --confirm-empty-destination only after verifying the target.")

    try:
        counts = migrate(arguments.sqlite_file)
    except (OSError, ValueError) as error:
        print(f"Migration stopped: {error}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Migration stopped because a database operation failed. "
            "Check the source file and PostgreSQL connection privately.",
            file=sys.stderr,
        )
        return 1

    print("SQLite rows copied to PostgreSQL:")
    for table_name, count in counts.items():
        print(f"  {table_name}: {count}")
    print("Migration completed. The SQLite source file was not changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
