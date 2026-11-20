"""
Ingestion script for ICIJ Offshore Leaks Database.
Indexes entities, officers, and relationships into a high-performance SQLite database (offshore_leaks.db)
with WAL mode and B-tree indexes for sub-millisecond lookups.
"""
import zipfile
import csv
import io
import sqlite3
import time
import os
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ZIP_PATH = "offshoreleaks datas/full-oldb.LATEST.zip"
DB_PATH = "offshore_leaks.db"

def ingest():
    if not os.path.exists(ZIP_PATH):
        logger.error("Offshore leaks zip file not found at %s", ZIP_PATH)
        return

    start_total = time.time()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=100000")

    conn.execute("CREATE TABLE IF NOT EXISTS entities (node_id TEXT PRIMARY KEY, name TEXT, jurisdiction TEXT, address TEXT, source_id TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS officers (node_id TEXT PRIMARY KEY, name TEXT, countries TEXT, source_id TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS relationships (start_node TEXT, end_node TEXT, rel_type TEXT, link TEXT, source_id TEXT)")

    z = zipfile.ZipFile(ZIP_PATH)

    # 1. Entities
    t0 = time.time()
    logger.info("Ingesting entities...")
    with z.open("nodes-entities.csv") as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        next(r)
        batch = []
        for row in r:
            batch.append((row[0], row[1], row[4], row[7], row[18]))
            if len(batch) >= 50000:
                conn.executemany("INSERT OR IGNORE INTO entities VALUES (?, ?, ?, ?, ?)", batch)
                batch = []
        if batch:
            conn.executemany("INSERT OR IGNORE INTO entities VALUES (?, ?, ?, ?, ?)", batch)
    logger.info("Entities complete in %.2fs", time.time() - t0)

    # 2. Officers
    t0 = time.time()
    logger.info("Ingesting officers...")
    with z.open("nodes-officers.csv") as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        next(r)
        batch = []
        for row in r:
            batch.append((row[0], row[1], row[2], row[4]))
            if len(batch) >= 50000:
                conn.executemany("INSERT OR IGNORE INTO officers VALUES (?, ?, ?, ?)", batch)
                batch = []
        if batch:
            conn.executemany("INSERT OR IGNORE INTO officers VALUES (?, ?, ?, ?)", batch)
    logger.info("Officers complete in %.2fs", time.time() - t0)

    # 3. Relationships
    t0 = time.time()
    logger.info("Ingesting relationships...")
    with z.open("relationships.csv") as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        next(r)
        batch = []
        for row in r:
            batch.append((row[0], row[1], row[2], row[3], row[7]))
            if len(batch) >= 50000:
                conn.executemany("INSERT OR IGNORE INTO relationships VALUES (?, ?, ?, ?, ?)", batch)
                batch = []
        if batch:
            conn.executemany("INSERT OR IGNORE INTO relationships VALUES (?, ?, ?, ?, ?)", batch)
    logger.info("Relationships complete in %.2fs", time.time() - t0)

    # 4. Indexes
    t0 = time.time()
    logger.info("Building B-Tree indexes...")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entities_name ON entities(name COLLATE NOCASE)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_officers_name ON officers(name COLLATE NOCASE)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rel_start ON relationships(start_node)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rel_end ON relationships(end_node)")
    conn.commit()
    logger.info("Indexes complete in %.2fs", time.time() - t0)

    conn.execute("PRAGMA synchronous=NORMAL")
    conn.close()
    logger.info("All done! Total time: %.2fs", time.time() - start_total)

if __name__ == "__main__":
    ingest()
