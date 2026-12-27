import subprocess

import pytest

from verifybackup import (
    PASSWORD,
    TEST_CONTAINER,
    USER,
    IncompleteBackupError,
    check_backup_is_complete,
    counts_match,
    get_differences,
    remove_test_container,
    restore_backup,
    start_test_container,
)


#################################### FIXTURES #######################################################

# Test file with the "Dump completed" line
@pytest.fixture
def complete_file(tmp_path):
    path = tmp_path / "complete.sql"
    with open(path, "w", encoding="latin-1") as sql_file:
        sql_file.write("Dump completed")
    return path


# Test file without the "Dump completed" line, which is not valid SQL either
@pytest.fixture
def broken_file(tmp_path):
    path = tmp_path / "broken.sql"
    with open(path, "w", encoding="latin-1") as sql_file:
        sql_file.write("Dummy line")
    return path


# Start the test container and remove it at the end
@pytest.fixture
def container():
    start_test_container()
    yield [TEST_CONTAINER, USER, PASSWORD]
    remove_test_container()


#################################### UNIT TESTS #####################################################

def test_complete_backup_is_accepted(complete_file):
    assert check_backup_is_complete(complete_file)


def test_incomplete_backup_is_rejected(broken_file):
    with pytest.raises(IncompleteBackupError):
        check_backup_is_complete(broken_file)


@pytest.mark.parametrize("prod_counts,backup_counts,expected",
                         [({'actor': 2}, {'actor': 2}, True),
                          ({'actor': 2}, {'actor': 1}, False),
                          ({'actor': 2}, {}, False),
                          ({'actor': 2, 'actor2': 4}, {'actor': 1, 'actor2': 5}, False),
                          ({'actor': 2, 'film': 5}, {'film': 5}, False),
                          ])
def test_counts_match(prod_counts, backup_counts, expected):
    assert counts_match(prod_counts, backup_counts) == expected


@pytest.mark.parametrize("prod_counts,backup_counts,expected",
                         [({'actor': 2}, {'actor': 1}, [['actor', 2, 1]]),
                          ({'actor': 2}, {'actor': 2}, []),
                          ({'actor': 2, 'film': 5}, {'film': 5}, [['actor', 2, None]]),
                          ])
def test_get_differences(prod_counts, backup_counts, expected):
    assert get_differences(prod_counts, backup_counts) == expected


#################################### INTEGRATION TESTS (NEED DOCKER) ################################

@pytest.mark.integration
def test_restore_fails_with_invalid_sql(container, broken_file):
    with pytest.raises(subprocess.CalledProcessError) as err:
        restore_backup(*container, broken_file)
    assert b"ERROR 1064" in err.value.stderr