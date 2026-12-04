"""Private reports and reviewer-approved samples. Ticket IDs are unguessable receipt tokens."""

import argparse
import base64
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Column, DateTime, String, Text, insert, select, text, update

from .config import Settings
from .database import Base, engine_for
from .visual import MAX_DISTANCE


class Report(Base):
    __tablename__ = "link_reports"
    ticket = Column(String(36), primary_key=True)
    url_digest = Column(String(64), nullable=False, index=True)
    hostname = Column(String(253), nullable=False)
    kind = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, index=True)
    note = Column(Text, nullable=False)
    review_note = Column(Text, nullable=False)
    created = Column(DateTime(timezone=True), nullable=False)
    fingerprint = Column(String(16))
    screenshot = Column(Text)


def submit(engine, key, host, kind, note, preview):
    ticket = str(uuid4())
    with engine.begin() as conn:
        conn.execute(
            insert(Report).values(
                ticket=ticket,
                url_digest=key,
                hostname=host,
                kind=kind,
                note=note,
                review_note="",
                status="pending",
                created=datetime.now(timezone.utc),
                fingerprint=preview.get("fingerprint"),
                screenshot=preview.get("jpeg"),
            )
        )
    return {"ticket": ticket, "status": "pending"}


def receipt(engine, ticket):
    with engine.connect() as conn:
        row = (
            conn.execute(select(Report.status, Report.review_note).where(Report.ticket == ticket))
            .mappings()
            .first()
        )
    return dict(row) if row else None


PUBLIC_KINDS = ("public_phishing", "public_mistake")


def library(engine):
    with engine.connect() as conn:
        rows = (
            conn.execute(
                select(Report.hostname, Report.status, Report.created)
                .where(Report.kind.in_(PUBLIC_KINDS), Report.status.in_(["phishing", "legitimate"]))
                .order_by(Report.created.desc(), Report.ticket.desc())
                .limit(50)
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


def evidence(engine, key, host, fingerprint):
    with engine.connect() as conn:
        record = (
            conn.execute(
                select(Report.status)
                .where(Report.url_digest == key, Report.status.in_(["phishing", "legitimate"]))
                .order_by(Report.created.desc())
                .limit(1)
            )
            .mappings()
            .first()
        )
        matches = []
        if fingerprint:
            rows = conn.execute(
                select(Report.ticket, Report.hostname, Report.fingerprint)
                .where(
                    Report.status == "phishing",
                    Report.kind.in_(PUBLIC_KINDS),
                    Report.hostname != host,
                    Report.fingerprint.is_not(None),
                )
                .order_by(Report.created.desc())
                .limit(1000)
            )
            for ticket, hostname, fp in rows:
                distance = (int(fp, 16) ^ int(fingerprint, 16)).bit_count()
                if distance <= MAX_DISTANCE:
                    matches.append((distance, ticket, hostname))
        sample = None
        if matches:
            distance, ticket, hostname = min(matches)
            image = conn.scalar(select(Report.screenshot).where(Report.ticket == ticket))
            sample = {"hostname": hostname, "jpeg": image, "distance": distance}
    return {"review": dict(record) if record else None, "similar": sample}


def main():
    parser = argparse.ArgumentParser(description="Local reviewer console")
    parser.add_argument(
        "action", choices=["show", "list", "phishing", "legitimate", "dismissed", "withdraw"]
    )
    parser.add_argument("--ticket")
    parser.add_argument("--reason")
    parser.add_argument("--save-image", type=Path)
    args = parser.parse_args()
    engine = engine_for(Settings().database_url)
    with engine.begin() as conn:
        if args.action == "list":
            for row in conn.execute(
                select(Report.ticket, Report.hostname, Report.kind, Report.note).where(
                    Report.status == "pending"
                )
            ):
                print(tuple(row))
            return
        if args.action == "show" and args.ticket:
            row = (
                conn.execute(select(Report.__table__).where(Report.ticket == args.ticket))
                .mappings()
                .first()
            )
            if row is None:
                parser.error("Unknown ticket")
            print(repr({k: row[k] for k in ("hostname", "kind", "note", "status", "created")}))
            if args.save_image and row["screenshot"]:
                with args.save_image.open("xb") as stream:
                    stream.write(base64.b64decode(row["screenshot"], validate=True))
            return
        if not args.ticket or not args.reason:
            parser.error("Review requires --ticket and --reason")
        if args.action == "withdraw":
            values = dict(
                status="withdrawn", review_note=args.reason, screenshot=None, fingerprint=None
            )
        else:
            values = dict(status=args.action, review_note=args.reason)
        if args.action in {"phishing", "legitimate"}:
            digest = conn.scalar(select(Report.url_digest).where(Report.ticket == args.ticket))
            if digest is None:
                parser.error("Unknown ticket")
            if conn.dialect.name == "postgresql":
                conn.execute(
                    text("select pg_advisory_xact_lock(:key)"), {"key": int(digest[:15], 16)}
                )
            conn.execute(
                update(Report)
                .where(
                    Report.url_digest == digest,
                    Report.ticket != args.ticket,
                    Report.status.in_(["phishing", "legitimate"]),
                )
                .values(status="superseded", screenshot=None, fingerprint=None)
            )
        affected = conn.execute(update(Report).where(Report.ticket == args.ticket).values(**values))
        if not affected.rowcount:
            parser.error("Unknown ticket")


if __name__ == "__main__":
    main()
