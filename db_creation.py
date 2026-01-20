import os
import random
import sqlite3
from datetime import datetime, timedelta

R = random.Random(11)

OUT_DIR = "out"
VOCE_DB = os.path.join(OUT_DIR, "voce.db")
DATE_DB = os.path.join(OUT_DIR, "date.db")


def rfloat(a: float, b: float, nd: int = 2) -> float:
    x = a + (b - a) * R.random()
    return round(x, nd)


def rint(a: int, b: int) -> int:
    lo, hi = (a, b) if a <= b else (b, a)
    return R.randint(lo, hi)


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def ensure_dirs() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)


SCHEMA_VOCE = """
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_voice_denorm;
DROP TABLE IF EXISTS voice_umts_stats;
DROP TABLE IF EXISTS voice_gsm_stats;
DROP TABLE IF EXISTS voice_general;

CREATE TABLE voice_general (
  task_id            INTEGER PRIMARY KEY,
  device_id          INTEGER NOT NULL,
  call_start_time    TEXT NOT NULL,
  call_end_time      TEXT NOT NULL,
  call_start_tech    TEXT NOT NULL,
  call_end_tech      TEXT NOT NULL,
  average_speed_kmh  REAL NOT NULL,
  connection_setup_s REAL NOT NULL,
  start_latitude     REAL,
  start_longitude    REAL,
  end_latitude       REAL,
  end_longitude      REAL,
  completion_result  TEXT NOT NULL
);

CREATE TABLE voice_gsm_stats (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id         INTEGER NOT NULL,
  sample_no       INTEGER NOT NULL,
  sample_time     TEXT NOT NULL,
  rx_lev_dbm      REAL NOT NULL,
  rx_qual         INTEGER NOT NULL,
  FOREIGN KEY(task_id) REFERENCES voice_general(task_id)
);

CREATE TABLE voice_umts_stats (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id         INTEGER NOT NULL,
  sample_no       INTEGER NOT NULL,
  sample_time     TEXT NOT NULL,
  as_rscp_dbm     REAL NOT NULL,
  as_ecno_db      REAL NOT NULL,
  psc             INTEGER NOT NULL,
  sir_db          REAL NOT NULL,
  FOREIGN KEY(task_id) REFERENCES voice_general(task_id)
);

CREATE INDEX idx_voice_gsm_task ON voice_gsm_stats(task_id);
CREATE INDEX idx_voice_umts_task ON voice_umts_stats(task_id);

CREATE VIEW v_voice_denorm AS
SELECT
  g.task_id,
  g.device_id,
  g.call_start_time,
  g.call_end_time,
  g.call_start_tech,
  g.call_end_tech,
  g.average_speed_kmh,
  g.connection_setup_s,
  g.start_latitude,
  g.start_longitude,
  g.end_latitude,
  g.end_longitude,
  g.completion_result,
  MIN(gs.rx_lev_dbm)   AS gsm_min_rx_lev_dbm,
  MIN(gs.rx_qual)      AS gsm_min_rx_qual,
  MIN(us.as_rscp_dbm)  AS umts_min_as_rscp_dbm,
  MIN(us.as_ecno_db)   AS umts_min_as_ecno_db
FROM voice_general g
LEFT JOIN voice_gsm_stats gs  ON gs.task_id = g.task_id
LEFT JOIN voice_umts_stats us ON us.task_id = g.task_id
GROUP BY g.task_id;
"""

SCHEMA_DATE = """
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_data_denorm;
DROP TABLE IF EXISTS data_lte_stats;
DROP TABLE IF EXISTS data_umts_stats;
DROP TABLE IF EXISTS data_general;

CREATE TABLE data_general (
  task_id            INTEGER PRIMARY KEY,
  device_id          INTEGER NOT NULL,
  task_name          TEXT NOT NULL,
  task_start_time    TEXT NOT NULL,
  task_end_time      TEXT NOT NULL,
  task_start_tech    TEXT NOT NULL,
  task_end_tech      TEXT NOT NULL,
  average_speed_kmh  REAL NOT NULL,
  start_latitude     REAL,
  start_longitude    REAL,
  end_latitude       REAL,
  end_longitude      REAL,
  completion_result  TEXT NOT NULL
);

CREATE TABLE data_umts_stats (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id         INTEGER NOT NULL,
  sample_no       INTEGER NOT NULL,
  sample_time     TEXT NOT NULL,
  as_rscp_dbm     REAL NOT NULL,
  as_ecno_db      REAL NOT NULL,
  psc             INTEGER NOT NULL,
  FOREIGN KEY(task_id) REFERENCES data_general(task_id)
);

CREATE TABLE data_lte_stats (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id         INTEGER NOT NULL,
  sample_no       INTEGER NOT NULL,
  sample_time     TEXT NOT NULL,
  rsrp_dbm        REAL NOT NULL,
  rsrq_db         REAL NOT NULL,
  pci             INTEGER NOT NULL,
  cinr_db         REAL NOT NULL,
  dl_mbps         REAL NOT NULL,
  ul_mbps         REAL NOT NULL,
  FOREIGN KEY(task_id) REFERENCES data_general(task_id)
);

CREATE INDEX idx_data_umts_task ON data_umts_stats(task_id);
CREATE INDEX idx_data_lte_task ON data_lte_stats(task_id);

CREATE VIEW v_data_denorm AS
SELECT
  g.task_id,
  g.device_id,
  g.task_name,
  g.task_start_time,
  g.task_end_time,
  g.task_start_tech,
  g.task_end_tech,
  g.average_speed_kmh,
  g.start_latitude,
  g.start_longitude,
  g.end_latitude,
  g.end_longitude,
  g.completion_result,
  MAX(u.as_rscp_dbm) AS umts_max_as_rscp_dbm,
  MAX(u.as_ecno_db)  AS umts_max_as_ecno_db,
  MAX(l.rsrp_dbm)    AS lte_max_rsrp_dbm,
  MAX(l.rsrq_db)     AS lte_max_rsrq_db,
  MAX(l.cinr_db)     AS lte_max_cinr_db,
  MAX(l.dl_mbps)     AS lte_max_dl_mbps,
  MAX(l.ul_mbps)     AS lte_max_ul_mbps
FROM data_general g
LEFT JOIN data_umts_stats u ON u.task_id = g.task_id
LEFT JOIN data_lte_stats  l ON l.task_id = g.task_id
GROUP BY g.task_id;
"""


def build_voce_db(path: str) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_VOCE)

        n_calls = 50
        samples = 30
        gran_s = 11

        devices = [1, 2, 3, 4, 5]
        techs = ["GSM", "UMTS"]
        completion = ["Completed", "Dropped", "Failed"]

        base = datetime(2026, 1, 1, 10, 0, 0)

        for task_id in range(1, n_calls + 1):
            device_id = R.choice(devices)

            call_start_tech = R.choice(techs)
            call_end_tech = R.choice(techs)

            call_start = base + timedelta(minutes=(task_id - 1) * 15)
            call_end = call_start + timedelta(seconds=samples * gran_s)

            avg_speed = rfloat(20, 60, 1)
            setup = rfloat(3.2, 4.2, 2)

            lat0 = rfloat(44.35, 44.55, 6)
            lon0 = rfloat(25.95, 26.20, 6)
            lat1 = lat0 + rfloat(-0.01, 0.01, 6)
            lon1 = lon0 + rfloat(-0.01, 0.01, 6)

            comp = R.choices(completion, weights=[0.85, 0.10, 0.05], k=1)[0]

            conn.execute(
                """
                INSERT INTO voice_general(
                  task_id, device_id, call_start_time, call_end_time,
                  call_start_tech, call_end_tech, average_speed_kmh,
                  connection_setup_s, start_latitude, start_longitude,
                  end_latitude, end_longitude, completion_result
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (task_id, device_id, iso(call_start), iso(call_end),
                 call_start_tech, call_end_tech, avg_speed, setup,
                 lat0, lon0, lat1, lon1, comp)
            )

            gsm_only = (task_id % 2 == 1)
            umts_only = not gsm_only

            for sample_no in range(1, samples + 1):
                t = call_start + timedelta(seconds=(sample_no - 1) * gran_s)

                if gsm_only:
                    rx_lev = rfloat(-90, -86, 1)
                    rx_qual = rint(1, 2)
                    conn.execute(
                        """
                        INSERT INTO voice_gsm_stats(task_id, sample_no, sample_time, rx_lev_dbm, rx_qual)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (task_id, sample_no, iso(t), rx_lev, rx_qual)
                    )

                if umts_only:
                    as_rscp = rfloat(-77, -75, 1)
                    as_ecno = rfloat(-8, -5, 1)
                    psc = rint(200, 220)
                    sir = rfloat(10, 11, 2)
                    conn.execute(
                        """
                        INSERT INTO voice_umts_stats(task_id, sample_no, sample_time, as_rscp_dbm, as_ecno_db, psc, sir_db)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (task_id, sample_no, iso(t), as_rscp, as_ecno, psc, sir)
                    )

        conn.commit()
    finally:
        conn.close()


def build_date_db(path: str) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_DATE)

        n_sessions = 50
        samples = 20
        gran_s = 20

        devices = [1, 2, 3, 4, 5]
        techs = ["GSM", "UMTS", "LTE"]
        task_names = ["Download", "Upload"]
        completion = ["Completed", "Dropped", "Failed"]

        base = datetime(2026, 1, 1, 12, 0, 0)

        for task_id in range(1, n_sessions + 1):
            device_id = R.choice(devices)

            task_name = R.choice(task_names)
            start_tech = R.choice(techs)
            end_tech = R.choice(techs)

            start = base + timedelta(minutes=(task_id - 1) * 12)
            end = start + timedelta(seconds=samples * gran_s)

            avg_speed = rfloat(41, 55, 1)

            lat0 = rfloat(44.35, 44.55, 6)
            lon0 = rfloat(25.95, 26.20, 6)
            lat1 = lat0 + rfloat(-0.015, 0.015, 6)
            lon1 = lon0 + rfloat(-0.015, 0.015, 6)

            comp = R.choices(completion, weights=[0.90, 0.07, 0.03], k=1)[0]

            conn.execute(
                """
                INSERT INTO data_general(
                  task_id, device_id, task_name, task_start_time, task_end_time,
                  task_start_tech, task_end_tech, average_speed_kmh,
                  start_latitude, start_longitude, end_latitude, end_longitude, completion_result
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (task_id, device_id, task_name, iso(start), iso(end),
                 start_tech, end_tech, avg_speed, lat0, lon0, lat1, lon1, comp)
            )

            umts_only = (task_id % 2 == 0)
            lte_only = not umts_only

            for sample_no in range(1, samples + 1):
                t = start + timedelta(seconds=(sample_no - 1) * gran_s)

                if umts_only:
                    as_rscp = rfloat(-77, -75, 1)
                    as_ecno = rfloat(-11, -9, 1)
                    psc = rint(210, 240)
                    conn.execute(
                        """
                        INSERT INTO data_umts_stats(task_id, sample_no, sample_time, as_rscp_dbm, as_ecno_db, psc)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (task_id, sample_no, iso(t), as_rscp, as_ecno, psc)
                    )

                if lte_only:
                    rsrp = rfloat(-82, -80, 1)
                    rsrq = rfloat(-16, -15, 1)
                    pci = rint(320, 340)
                    cinr = rfloat(10, 11, 2)
                    dl = rfloat(40, 100, 2)
                    ul = rfloat(4, 10, 2)
                    conn.execute(
                        """
                        INSERT INTO data_lte_stats(task_id, sample_no, sample_time, rsrp_dbm, rsrq_db, pci, cinr_db, dl_mbps, ul_mbps)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (task_id, sample_no, iso(t), rsrp, rsrq, pci, cinr, dl, ul)
                    )

        conn.commit()
    finally:
        conn.close()


def validate() -> None:
    v = sqlite3.connect(VOCE_DB)
    d = sqlite3.connect(DATE_DB)
    try:
        vg = v.execute("SELECT COUNT(*) FROM voice_general").fetchone()[0]
        if vg != 50:
            raise RuntimeError(f"voice_general count expected 50, got {vg}")

        dg = d.execute("SELECT COUNT(*) FROM data_general").fetchone()[0]
        if dg != 50:
            raise RuntimeError(f"data_general count expected 50, got {dg}")

        min_rx, max_rx = v.execute("SELECT MIN(rx_lev_dbm), MAX(rx_lev_dbm) FROM voice_gsm_stats").fetchone()
        if min_rx is not None and (min_rx < -90 or max_rx > -86):
            raise RuntimeError(f"voice_gsm_stats.rx_lev_dbm out of range: min={min_rx}, max={max_rx}")

        min_dl, max_dl = d.execute("SELECT MIN(dl_mbps), MAX(dl_mbps) FROM data_lte_stats").fetchone()
        if min_dl is not None and (min_dl < 40 or max_dl > 100):
            raise RuntimeError(f"data_lte_stats.dl_mbps out of range: min={min_dl}, max={max_dl}")

    finally:
        v.close()
        d.close()


def main() -> None:
    ensure_dirs()

    if os.path.exists(VOCE_DB):
        os.remove(VOCE_DB)
    if os.path.exists(DATE_DB):
        os.remove(DATE_DB)

    build_voce_db(VOCE_DB)
    build_date_db(DATE_DB)
    validate()

    print("OK")
    print(f"Generated: {VOCE_DB}")
    print(f"Generated: {DATE_DB}")
    print("Metabase: use v_voice_denorm and v_data_denorm views for dashboards.")


if __name__ == "__main__":
    main()
