"""Check that a MariaDB backup can really be restored.

Restores the backup in a disposable container and compares the row count of
every table with the production database.

Usage:
    python verify_backup.py                  take a new backup and verify it
    python verify_backup.py file.sql         verify an existing backup
    python verify_backup.py --seed           load Sakila into production (replaces its data)
"""

import argparse
import os
import subprocess as sp
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table


#################################### SETTINGS #######################################################

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backupdocker"

USER = "root"
PASSWORD = os.getenv("PASSWORD")

PROD_CONTAINER = "mariadb-dev-prod"
TEST_CONTAINER = "mariadb-backup"
PROD_DB = "sakila"
TEST_DB = "sakilaBackup"

BACKUP_FILE = BASE_DIR / "backup.sql"
SAKILA_FILES = ["sakila-schema.sql", "sakila-data.sql"]

console = Console()


class IncompleteBackupError(Exception):
    pass


#################################### CONTAINERS #####################################################

def start_production():
    sp.run(["docker", "compose", "up", "-d", "--wait"], check=True, cwd=BASE_DIR, capture_output=True)


def stop_production():
    sp.run(["docker", "compose", "stop"], check=True, cwd=BASE_DIR, capture_output=True)


def start_test_container():
    sp.run(["docker", "compose", "up", "-d", "--wait"], check=True, cwd=BACKUP_DIR, capture_output=True)


def remove_test_container():
    # -v also deletes the data: every check must start from an empty database
    sp.run(["docker", "compose", "down", "-v"], check=True, cwd=BACKUP_DIR, capture_output=True)


#################################### BACKUP #########################################################

def seed_production(container, user, password):
    for name in SAKILA_FILES:
        with open(BASE_DIR / name, "rb") as sql_file:
            sp.run(["docker", "exec", "-i", container, "mariadb", f"-u{user}", f"-p{password}"],
                   stdin=sql_file, check=True, capture_output=True)


def create_backup(backup_file, container, user, password):
    with open(backup_file, "wb") as sql_file:
        sp.run(["docker", "exec", container, "mariadb-dump", f"-u{user}", f"-p{password}", PROD_DB],
               stdout=sql_file, stderr=sp.PIPE, check=True)
    return backup_file


def check_backup_is_complete(backup_file):
    # mariadb-dump writes this line at the end: if it is missing, the file was cut off
    with open(backup_file, "r", encoding="latin-1") as sql_file:
        for line in sql_file:
            if "Dump completed" in line:
                return True
    raise IncompleteBackupError('The backup is incomplete: the "Dump completed" line is missing')


def restore_backup(container, user, password, backup_file):
    sp.run(["docker", "exec", container, "mariadb", f"-u{user}", f"-p{password}",
            "-e", f"CREATE DATABASE IF NOT EXISTS {TEST_DB};"],
           timeout=10, check=True, capture_output=True)
    with open(backup_file, "rb") as sql_file:
        sp.run(["docker", "exec", "-i", container, "mariadb", f"-u{user}", f"-p{password}", TEST_DB],
               stdin=sql_file, timeout=300, check=True, capture_output=True)


#################################### COMPARISON #####################################################

def run_query(container, database, user, password, query):
    result = sp.run(["docker", "exec", container, "mariadb", f"-u{user}", f"-p{password}", database,
                     "--skip-column-names", "-e", query],
                    timeout=60, check=True, capture_output=True, text=True, encoding="utf-8")
    return result.stdout.splitlines()


def count_rows_per_table(container, database, user, password):
    rows_per_table = {}
    for table in run_query(container, database, user, password, "SHOW TABLES;"):
        count = run_query(container, database, user, password, f"SELECT COUNT(*) FROM `{table}`;")
        rows_per_table[table] = int(count[0])
    return rows_per_table


def counts_match(prod_counts, backup_counts):
    return prod_counts == backup_counts


def get_differences(prod_counts, backup_counts):
    differences = []
    for table in prod_counts:
        if prod_counts[table] != backup_counts.get(table):
            differences.append([table, prod_counts[table], backup_counts.get(table)])
    return differences


def compare_with_production():
    with console.status("Counting the rows of every table..."):
        prod_counts = count_rows_per_table(PROD_CONTAINER, PROD_DB, USER, PASSWORD)
        backup_counts = count_rows_per_table(TEST_CONTAINER, TEST_DB, USER, PASSWORD)

    show_comparison(prod_counts, backup_counts)
    match = counts_match(prod_counts, backup_counts)
    if match:
        show_success(prod_counts)
    else:
        show_differences(get_differences(prod_counts, backup_counts))
    return match


#################################### OUTPUT #########################################################

def show_step(number, text):
    console.print(f"\n[bold cyan]STEP {number}[/bold cyan]  {text}")


def show_ok(text):
    console.print(f"  [green]OK[/green]  {escape(text)}")


def show_comparison(prod_counts, backup_counts):
    table_view = Table(title="Rows per table")
    table_view.add_column("Table", style="cyan")
    table_view.add_column("Production", justify="right")
    table_view.add_column("Backup", justify="right")
    table_view.add_column("Status", justify="center")

    for table, prod in prod_counts.items():
        backup = backup_counts.get(table)
        if prod == backup:
            table_view.add_row(table, str(prod), str(backup), "[green]OK[/green]")
        else:
            text = "missing" if backup is None else str(backup)
            table_view.add_row(table, str(prod), text, "MISMATCH", style="bold red")
    console.print(table_view)


def show_success(prod_counts):
    console.print(Panel(f"The backup was fully restored: all {len(prod_counts)} tables match production.",
                        title="BACKUP VERIFIED", border_style="green"))


def show_differences(differences):
    lines = []
    for table, prod, backup in differences:
        if backup is None:
            lines.append(f"[bold]{table}[/bold]: the table is missing from the backup")
        else:
            lines.append(f"[bold]{table}[/bold]: {prod} in production, {backup} in the backup ({backup - prod:+})")
    if not lines:
        lines.append("The backup has tables that are not in production.")
    console.print(Panel("\n".join(lines), title="BACKUP DOES NOT MATCH", border_style="red"))


def show_failure(reason):
    console.print(Panel(escape(reason), title="FAILED", border_style="red"))


#################################### MAIN FLOW ######################################################

def get_error_reason(error):
    """The real reason is in stderr, which can be bytes or text."""
    detail = error.stderr or ""
    if isinstance(detail, bytes):
        detail = detail.decode("utf-8", errors="replace")
    # MariaDB repeats all the SQL that failed before the error: the ERROR line is enough
    error_lines = [line for line in detail.splitlines() if line.startswith("ERROR")]
    if error_lines:
        return "\n".join(error_lines)
    return detail.strip() or f"A command ended with code {error.returncode} and gave no details."


def clean_up():
    # One by one: if the first fails, the second still runs
    for description, action in [("Production stopped", stop_production),
                                ("Test container removed", remove_test_container)]:
        try:
            action()
            show_ok(description)
        except sp.CalledProcessError as error:
            console.print(f"  [yellow]WARNING[/yellow]  Clean-up failed: {escape(get_error_reason(error))}")


def verify(backup_file=None, seed=False):
    """Return True only if the restored backup matches production."""
    try:
        show_step(1, "Prepare the containers")
        with console.status("Starting production and the test container..."):
            remove_test_container()  # in case a previous run was interrupted
            start_production()
            start_test_container()
        show_ok("Both containers are ready")

        if seed:
            with console.status("Loading Sakila into production..."):
                seed_production(PROD_CONTAINER, USER, PASSWORD)
            show_ok("Sakila loaded into production")

        show_step(2, "Get the backup")
        if backup_file is None:
            with console.status("Taking a backup of production..."):
                backup_file = create_backup(BACKUP_FILE, PROD_CONTAINER, USER, PASSWORD)
            show_ok(f"Backup created: {Path(backup_file).name}")
        else:
            show_ok(f"Using an existing backup: {Path(backup_file).name}")

        show_step(3, "Check that the file is complete")
        check_backup_is_complete(backup_file)
        show_ok("The file is complete")

        show_step(4, "Restore it in the test container")
        with console.status("Importing the backup..."):
            restore_backup(TEST_CONTAINER, USER, PASSWORD, backup_file)
        show_ok("Imported without errors")

        show_step(5, "Compare it with production")
        return compare_with_production()

    except IncompleteBackupError as error:
        show_failure(str(error))
    except sp.CalledProcessError as error:
        show_failure(get_error_reason(error))
    except sp.TimeoutExpired as error:
        show_failure(f"A command did not respond within {error.timeout} seconds.")
    finally:
        console.print("\n[bold cyan]CLEAN-UP[/bold cyan]")
        clean_up()
    return False


def main():
    parser = argparse.ArgumentParser(description="Check that a MariaDB backup can really be restored.")
    parser.add_argument("backup_file", nargs="?", type=Path,
                        help="an existing .sql backup; if omitted, a new one is taken")
    parser.add_argument("--seed", action="store_true",
                        help="load Sakila into production first (REPLACES the current sakila database)")
    args = parser.parse_args()

    if not PASSWORD:
        parser.error("PASSWORD is not set: copy .env.example to .env and fill it in")
    if args.backup_file and not args.backup_file.is_file():
        parser.error(f"file not found: {args.backup_file}")

    # 0 = the backup works, 1 = it does not, so other programs can tell too
    sys.exit(0 if verify(args.backup_file, args.seed) else 1)


if __name__ == "__main__":
    main()