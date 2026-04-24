"""
90-day cold archive for pgvector memories.

Moves agent_memories older than 90 days to a GCS JSON archive,
then deletes them from Postgres to keep the hot index fast.

Run as a cron or background task:
  python3 -m services.cold_archive
"""

import os
import json
import time
import logging
from datetime import datetime, timezone, timedelta

import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
GCS_BUCKET = os.getenv("ARCHIVE_GCS_BUCKET", "pixel-village-cold-archive")
ARCHIVE_DAYS = int(os.getenv("ARCHIVE_DAYS", "90"))

logger = logging.getLogger("cold_archive")


def _get_conn():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def archive_old_memories():
    cutoff = datetime.now(timezone.utc) - timedelta(days=ARCHIVE_DAYS)
    logger.info(f"Archiving memories older than {cutoff.date()} ({ARCHIVE_DAYS} days)")

    with _get_conn() as conn:
        rows = conn.execute(
            """SELECT id, agent_id, content, tags, memory_type, created_at
               FROM agent_memories
               WHERE created_at < %s
               ORDER BY created_at""",
            (cutoff,),
        ).fetchall()

    if not rows:
        logger.info("No memories to archive")
        return 0

    archive_entries = []
    ids_to_delete = []
    for r in rows:
        archive_entries.append({
            "id": str(r[0]),
            "agent_id": str(r[1]),
            "content": r[2],
            "tags": r[3],
            "memory_type": r[4],
            "created_at": str(r[5]),
        })
        ids_to_delete.append(r[0])

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archive_filename = f"memories_archive_{timestamp}.jsonl"

    try:
        from google.cloud import storage
        client = storage.Client()
        bucket = client.bucket(GCS_BUCKET)
        blob = bucket.blob(f"archives/{archive_filename}")
        content = "\n".join(json.dumps(e) for e in archive_entries)
        blob.upload_from_string(content, content_type="application/jsonl")
        logger.info(f"Uploaded {len(archive_entries)} memories to gs://{GCS_BUCKET}/archives/{archive_filename}")
    except ImportError:
        archive_dir = os.getenv("ARCHIVE_LOCAL_DIR", "/tmp/village-archives")
        os.makedirs(archive_dir, exist_ok=True)
        path = os.path.join(archive_dir, archive_filename)
        with open(path, "w") as f:
            for e in archive_entries:
                f.write(json.dumps(e) + "\n")
        logger.info(f"GCS not available — archived {len(archive_entries)} memories to {path}")

    with _get_conn() as conn:
        for chunk_start in range(0, len(ids_to_delete), 100):
            chunk = ids_to_delete[chunk_start:chunk_start + 100]
            placeholders = ",".join(["%s"] * len(chunk))
            conn.execute(
                f"DELETE FROM agent_memories WHERE id IN ({placeholders})",
                chunk,
            )
    logger.info(f"Deleted {len(ids_to_delete)} archived memories from hot index")
    return len(ids_to_delete)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    count = archive_old_memories()
    print(f"Archived {count} memories")
