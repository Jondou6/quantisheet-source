"""Dec 12: tables, columns and values a company file stored under other
programs' names are renamed in place when it opens (the old names are in
quantisheet_backoffice/extnames.py), and nothing stored is lost."""
import sqlite3

from quantisheet_backoffice import extnames, store


def test_an_older_company_file_opens_under_the_code_names(bo_home):
    path = str(bo_home / "data" / "company.qsbo")
    (bo_home / "data").mkdir(parents=True)
    conn = sqlite3.connect(path)
    (old_t, new_t), = list(extnames.LEGACY_DB_TABLES.items())[:1]
    conn.execute(f"CREATE TABLE {old_t} ({store.STD}, job_number TEXT)")
    conn.execute(f"INSERT INTO {old_t} (job_number) VALUES ('24-001')")
    ((tbl, old_c), new_c), = list(extnames.LEGACY_DB_COLUMNS.items())[:1]
    cols = store.TABLES[tbl].replace(new_c, old_c)
    conn.execute(f"CREATE TABLE {tbl} ({store.STD}, {cols})")
    conn.execute(f"INSERT INTO {tbl} (number, name, {old_c}) "
                 "VALUES ('5000', 'Materials', '5000-00')")
    (vt, vc, old_v), new_v = next(
        (k, v) for k, v in extnames.LEGACY_DB_VALUES.items()
        if k[0] == "connectors")
    conn.execute(f"CREATE TABLE {vt} ({store.STD}, {store.TABLES[vt]})")
    conn.execute(f"INSERT INTO {vt} ({vc}) VALUES (?)", (old_v,))
    conn.commit()
    conn.close()
    db = store.DB(path)
    assert db.rows(f"SELECT job_number FROM {new_t}")[0]["job_number"] == \
        "24-001"
    assert db.rows(f"SELECT {new_c} FROM {tbl}")[0][new_c] == "5000-00"
    assert db.rows(f"SELECT {vc} FROM {vt}")[0][vc] == new_v
    db.close()
    store.DB(path).close()                          # second open is a no-op
