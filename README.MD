# MariaDB Backup Verifier

# MariaDB Backup Verifier

![tests](https://github.com/bastianfreire76/mariadb-backup-verifier/actions/workflows/tests.yml/badge.svg)

A backup is only useful if you can restore it. This script restores a MariaDB
backup in a disposable Docker container and compares every table with production.

In testing, it caught 1 missing rows in a backup that imported without errors.

![The script finds missing rows](missingRows.png)

## How it works

1. Creates a backup of the production database with `mariadb-dump`.
2. Checks that the backup file is complete.
3. Restores it into an empty test container.
4. Compares the number of rows in every table with production.
5. Shows the result and deletes the test container.

## How to run it

You need Python 3 and Docker.

```
git clone https://github.com/bastianfreire76/mariadb-backup-verifier.git
cd mariadb-backup-verifier
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and choose a password. Then load the example
data (the Sakila database) and run the first check:

```
python verifybackup.py --seed
```

After that:

```
python verifybackup.py               # take a new backup and verify it
python verifybackup.py backup.sql    # verify an existing backup
```

The exit code is 0 if the backup is good and 1 if it is not.

## Tests

```
python -m pytest -m "not integration"    # fast tests
python -m pytest -m integration          # tests that need Docker
```

GitHub Actions runs both on every push.

## Limits

It compares row counts, not the content of each row.