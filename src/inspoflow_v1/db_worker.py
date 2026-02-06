"""DB worker for InspoFlow parse jobs.

This worker connects directly to the InspoFlow PostgreSQL database, dequeues
`project_parse_jobs` with status=queued, runs the script parsing pipeline, and
persists results into episodes/settings/shots tables.

Design goals:
- No HTTP callback and no dependency on the main server.
- Safe concurrent workers via FOR UPDATE SKIP LOCKED.
- Transactional persistence per job.

Runtime:
  export DATABASE_URL='postgres://...'
  python -m inspoflow_v1.db_worker --config config.toml

Or, if installed as a package:
  inspoflow-db-worker --config config.toml
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import requests

try:
    import psycopg
except Exception as e:  # pragma: no cover
    raise RuntimeError(
        "Missing dependency psycopg. Install with: pip install 'psycopg[binary]'"
    ) from e

from .config import load_config
from .core import process_text
from .models import EntityType


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParseJobRow:
    id: str
    project_id: str
    script_url: str
    episode_id: str
    style_code: str


def _fetch_text_from_url(url: str, timeout_s: float = 30.0) -> str:
    """Download UTF-8 text from URL (follows redirects)."""
    resp = requests.get(url, allow_redirects=True, timeout=timeout_s)
    resp.raise_for_status()
    # Always decode as UTF-8 (matches current API behavior).
    return resp.content.decode("utf-8")


def claim_queued_parse_jobs(conn: "psycopg.Connection[Any]", batch_size: int) -> list[ParseJobRow]:
    """Atomically claim queued parse jobs and mark them running."""
    sql = """
WITH picked AS (
  SELECT id
  FROM project_parse_jobs
  WHERE status = 'queued'::job_status
  ORDER BY created_at ASC
  LIMIT %s
  FOR UPDATE SKIP LOCKED
)
UPDATE project_parse_jobs j
SET status = 'running'::job_status,
    started_at = now(),
    updated_at = now(),
    error_message = NULL
FROM picked
WHERE j.id = picked.id
RETURNING
  j.id::text,
  j.project_id::text,
  coalesce(j.script_url, '') AS script_url,
  j.episode_id::text,
  coalesce(j.style_code, '') AS style_code;
"""
    with conn.transaction():
        rows = conn.execute(sql, (batch_size,)).fetchall()

    jobs: list[ParseJobRow] = []
    for r in rows:
        jobs.append(
            ParseJobRow(
                id=r[0],
                project_id=r[1],
                script_url=r[2],
                episode_id=r[3],
                style_code=r[4],
            )
        )
    return jobs


def mark_job_failed(conn: "psycopg.Connection[Any]", job_id: str, error_message: str) -> None:
    sql = """
UPDATE project_parse_jobs
SET status = 'failed'::job_status,
    finished_at = now(),
    updated_at = now(),
    error_message = %s
WHERE id = %s::uuid;
"""
    with conn.transaction():
        conn.execute(sql, (error_message[:2000], job_id))


def mark_job_succeeded(conn: "psycopg.Connection[Any]", job_id: str) -> None:
    sql = """
UPDATE project_parse_jobs
SET status = 'succeeded'::job_status,
    finished_at = now(),
    updated_at = now(),
    error_message = NULL
WHERE id = %s::uuid;
"""
    with conn.transaction():
        conn.execute(sql, (job_id,))


def ensure_episode_exists(conn: "psycopg.Connection[Any]", project_id: str, episode_id: str) -> None:
    """Ensure an episode row exists for the given UUID.

    Mirrors the main server logic: if the episode doesn't exist, create it with
    next episode_no for the project.
    """
    sql = """
INSERT INTO episodes (id, project_id, episode_no, title)
VALUES (
  %s::uuid,
  %s::uuid,
  (SELECT COALESCE(MAX(episode_no), 0) + 1 FROM episodes WHERE project_id = %s::uuid),
  'Episode ' || (SELECT COALESCE(MAX(episode_no), 0) + 1 FROM episodes WHERE project_id = %s::uuid)::text
)
ON CONFLICT (id) DO NOTHING;
"""
    conn.execute(sql, (episode_id, project_id, project_id, project_id))


def delete_existing_shots_for_episode(conn: "psycopg.Connection[Any]", project_id: str, episode_id: str) -> None:
    """Delete all shots under the given episode (guarded by project_id)."""
    sql = """
DELETE FROM shots
USING episodes e
WHERE shots.episode_id = e.id
  AND e.project_id = %s::uuid
  AND shots.episode_id = %s::uuid;
"""
    conn.execute(sql, (project_id, episode_id))


def upsert_setting(
    conn: "psycopg.Connection[Any]",
    project_id: str,
    setting_type: str,
    name: str,
    description: str | None,
    generation_prompt: str | None,
) -> str:
    """Upsert a setting and return its id."""
    sql = """
INSERT INTO settings (project_id, type, name, description, origin, generation_prompt)
VALUES (%s::uuid, %s::setting_type, %s, nullif(%s::text, ''), 'manual'::setting_origin, nullif(%s::text, ''))
ON CONFLICT (project_id, type, name) WHERE deleted_at IS NULL
DO UPDATE SET
  description = COALESCE(EXCLUDED.description, settings.description),
  generation_prompt = COALESCE(EXCLUDED.generation_prompt, settings.generation_prompt),
  updated_at = now()
RETURNING id::text;
"""
    row = conn.execute(sql, (project_id, setting_type, name, description, generation_prompt)).fetchone()
    if not row:
        raise RuntimeError("upsert setting returned no row")
    return row[0]


def insert_shot(
    conn: "psycopg.Connection[Any]",
    episode_id: str,
    sort_index: int,
    description: str,
    duration: float | None,
    prompt_video: str | None,
    prompt_first_frame: str | None,
    prompt_last_frame: str | None,
) -> str:
    sql = """
INSERT INTO shots (
  episode_id, sort_index, shot_no, description,
  duration, prompt_video, prompt_first_frame, prompt_last_frame
)
VALUES (
  %s::uuid, %s, NULL, nullif(%s::text, ''),
  %s, nullif(%s::text, ''), nullif(%s::text, ''), nullif(%s::text, '')
)
RETURNING id::text;
"""
    row = conn.execute(
        sql,
        (
            episode_id,
            sort_index,
            description,
            duration,
            prompt_video,
            prompt_first_frame,
            prompt_last_frame,
        ),
    ).fetchone()
    if not row:
        raise RuntimeError("insert shot returned no row")
    return row[0]


def link_shot_settings(conn: "psycopg.Connection[Any]", table: str, shot_id: str, setting_ids: list[str]) -> None:
    if not setting_ids:
        return
    # Defensive: avoid SQL injection on the table identifier.
    if table not in ("shot_scenes", "shot_characters", "shot_items"):
        raise ValueError(f"unexpected link table: {table!r}")
    sql = f"""
INSERT INTO {table} (shot_id, setting_id)
VALUES (%s::uuid, %s::uuid)
ON CONFLICT (shot_id, setting_id) DO NOTHING;
"""
    # psycopg3 implements `executemany()` on cursors, not on the connection.
    with conn.cursor() as cur:
        cur.executemany(sql, [(shot_id, sid) for sid in setting_ids])


def persist_parse_result(
    conn: "psycopg.Connection[Any]",
    *,
    project_id: str,
    episode_id: str,
    episode: Any,
    prompts: Any,
) -> None:
    """Persist parsed episode/entities/shots into DB (within an existing transaction)."""
    entity_id_to_setting_id: dict[str, str] = {}

    # 1) Upsert entities -> settings
    for entity_id, ent in (episode.entities or {}).items():
        if ent.type == EntityType.CHARACTER:
            setting_type = "character"
        elif ent.type == EntityType.SCENE:
            setting_type = "scene"
        elif ent.type == EntityType.PROP:
            setting_type = "item"
        else:
            continue

        generation_prompt = None
        if prompts and getattr(prompts, "entities", None):
            ep = prompts.entities.get(entity_id)
            if ep and getattr(ep, "asset_prompts", None):
                if len(ep.asset_prompts) > 0 and ep.asset_prompts[0]:
                    generation_prompt = ep.asset_prompts[0]

        setting_id = upsert_setting(
            conn,
            project_id=project_id,
            setting_type=setting_type,
            name=ent.name,
            description=getattr(ent, "brief", "") or None,
            generation_prompt=generation_prompt,
        )
        entity_id_to_setting_id[entity_id] = setting_id

    # 2) Ensure episode exists
    ensure_episode_exists(conn, project_id, episode_id)

    # 3) Delete existing shots
    delete_existing_shots_for_episode(conn, project_id, episode_id)

    # 4) Insert shots + links
    for shot in episode.shots or []:
        sequence = int(getattr(shot, "sequence", 0) or 0)
        if sequence <= 0:
            raise ValueError(f"invalid shot sequence: {sequence}")

        prompt_video = None
        prompt_first = None
        prompt_last = None
        duration = getattr(shot, "duration", None)

        if prompts and getattr(prompts, "shots", None):
            sp = prompts.shots.get(shot.id)
            if sp:
                prompt_video = getattr(sp, "video_prompt", None)
                prompt_first = getattr(sp, "first_frame", None)
                prompt_last = getattr(sp, "last_frame", None)
                if getattr(sp, "duration", None) is not None:
                    duration = sp.duration

        desc = getattr(shot, "visual_description", "") or ""
        dialogue = getattr(shot, "dialogue", None)
        if dialogue:
            desc = desc + "\n\nDialogue: " + str(dialogue)

        shot_db_id = insert_shot(
            conn,
            episode_id=episode_id,
            sort_index=sequence,
            description=desc,
            duration=duration,
            prompt_video=prompt_video,
            prompt_first_frame=prompt_first,
            prompt_last_frame=prompt_last,
        )

        scene_ids: list[str] = []
        char_ids: list[str] = []
        item_ids: list[str] = []

        for ref in getattr(shot, "entity_refs", []) or []:
            setting_id = entity_id_to_setting_id.get(ref)
            if not setting_id:
                continue
            ent = (episode.entities or {}).get(ref)
            if not ent:
                continue
            if ent.type == EntityType.CHARACTER:
                char_ids.append(setting_id)
            elif ent.type == EntityType.SCENE:
                scene_ids.append(setting_id)
            elif ent.type == EntityType.PROP:
                item_ids.append(setting_id)

        link_shot_settings(conn, "shot_scenes", shot_db_id, scene_ids)
        link_shot_settings(conn, "shot_characters", shot_db_id, char_ids)
        link_shot_settings(conn, "shot_items", shot_db_id, item_ids)


def process_one_job(conn: "psycopg.Connection[Any]", job: ParseJobRow, config_path: str) -> None:
    """Run pipeline for a single job and persist results."""
    if not job.script_url:
        raise ValueError("script_url is empty")
    if not job.episode_id:
        raise ValueError("episode_id is empty")

    genre = (job.style_code or "").strip() or "anime"

    logger.info(
        "parse job start job_id=%s project_id=%s episode_id=%s genre=%s",
        job.id,
        job.project_id,
        job.episode_id,
        genre,
    )

    cfg = load_config(config_path)
    cfg.run_id = job.id

    text = _fetch_text_from_url(job.script_url)

    result = process_text(
        text=text,
        cfg=cfg,
        source_name="db_worker",
        episode_title=job.episode_id,
        genre=genre,
    )

    episode = list(result.pipeline_result.episodes.values())[0] if result.pipeline_result.episodes else None
    if episode is None:
        raise RuntimeError("pipeline returned no episode")

    persist_parse_result(
        conn,
        project_id=job.project_id,
        episode_id=job.episode_id,
        episode=episode,
        prompts=result.prompts,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="inspoflow-db-worker",
        description="Consume InspoFlow project_parse_jobs and persist results to Postgres.",
    )
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL", ""),
        help="Postgres connection string (or set DATABASE_URL). If empty, falls back to [db].database_url in config.toml",
    )
    parser.add_argument(
        "--config",
        default=os.environ.get("INSPOFLOW_CONFIG", "config.toml"),
        help="AI config.toml path (default: config.toml)",
    )
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--once", action="store_true", help="Process once and exit")
    parser.add_argument("--verbose", action="store_true")

    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    database_url = (args.database_url or "").strip()
    if not database_url:
        cfg = load_config(args.config)
        database_url = (getattr(getattr(cfg, "db", None), "database_url", "") or "").strip()

    if not database_url:
        raise SystemExit(
            "DATABASE_URL is empty (set --database-url, env DATABASE_URL, or [db].database_url in config.toml)"
        )

    conn = psycopg.connect(database_url, autocommit=False)

    logger.info("db worker started")

    try:
        while True:
            jobs = claim_queued_parse_jobs(conn, args.batch_size)
            if not jobs:
                if args.once:
                    return 0
                time.sleep(args.poll_interval)
                continue

            for job in jobs:
                t0 = time.time()
                try:
                    with conn.transaction():
                        process_one_job(conn, job, args.config)
                    mark_job_succeeded(conn, job.id)
                    logger.info(
                        "parse job succeeded job_id=%s took_ms=%d",
                        job.id,
                        int((time.time() - t0) * 1000),
                    )
                except Exception as e:
                    logger.exception("parse job failed job_id=%s", job.id)
                    mark_job_failed(conn, job.id, str(e))

            if args.once:
                return 0

    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
