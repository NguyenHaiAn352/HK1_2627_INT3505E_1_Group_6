from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import insert, select, update

from api.extensions import db
from api.repositories.tables import collection_runs, platforms, vouchers
from api.tasks.celery_app import celery_app


def enqueue_collection(platform_id, user_id):
    now = datetime.now(timezone.utc)
    run_id = str(uuid4())
    db.session.execute(insert(collection_runs).values(
        id=run_id, platform_id=platform_id, source_type="ACCESSTRADE",
        triggered_by="MANUAL", status="QUEUED", total_fetched=0,
        inserted_count=0, updated_count=0, started_at=now,
    ))
    db.session.commit()
    try:
        collect_platforms.delay(run_id)
    except Exception:
        db.session.execute(update(collection_runs).where(collection_runs.c.id == run_id).values(
            status="FAILED", error_message="Không thể kết nối hàng đợi Celery.", finished_at=datetime.now(timezone.utc)
        ))
        db.session.commit()
        raise
    return dict(db.session.execute(select(collection_runs).where(collection_runs.c.id == run_id)).mappings().one())


@celery_app.task(name="api.tasks.collection_tasks.collect_platforms")
def collect_platforms(run_id):
    # The sample collector is intentionally empty until the AccessTrade adapter is configured.
    from api.factory import create_app
    from api.collectors.sample_collector import SampleCollector

    api = create_app()
    with api.app.app_context():
        run = db.session.execute(select(collection_runs).where(collection_runs.c.id == run_id)).mappings().first()
        if run is None:
            return
        now = datetime.now(timezone.utc)
        db.session.execute(update(collection_runs).where(collection_runs.c.id == run_id).values(
            status="RUNNING", started_at=now
        ))
        db.session.commit()
        try:
            query = select(platforms)
            if run["platform_id"]:
                query = query.where(platforms.c.id == run["platform_id"])
            selected_platforms = db.session.execute(query).mappings().all()
            fetched = []
            collector = SampleCollector()
            for platform in selected_platforms:
                fetched.extend(collector.collect(dict(platform)))
            inserted = 0
            updated = 0
            for item in fetched:
                existing = db.session.execute(select(vouchers.c.id).where(
                    vouchers.c.platform_id == item["platform_id"], vouchers.c.dedup_key == item["dedup_key"]
                )).first()
                if existing:
                    values = {k: v for k, v in item.items() if k not in {"id", "created_at", "platform_id", "dedup_key"}}
                    values["updated_at"] = now
                    db.session.execute(update(vouchers).where(vouchers.c.id == existing[0]).values(**values))
                    updated += 1
                else:
                    values = dict(item)
                    values.setdefault("id", str(uuid4()))
                    values.setdefault("created_at", now)
                    values.setdefault("updated_at", now)
                    db.session.execute(insert(vouchers).values(**values))
                    inserted += 1
            db.session.execute(update(collection_runs).where(collection_runs.c.id == run_id).values(
                status="COMPLETED", total_fetched=len(fetched), inserted_count=inserted,
                updated_count=updated, error_message=None, finished_at=datetime.now(timezone.utc),
            ))
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            db.session.execute(update(collection_runs).where(collection_runs.c.id == run_id).values(
                status="FAILED", error_message=str(exc)[:2000], finished_at=datetime.now(timezone.utc),
            ))
            db.session.commit()
