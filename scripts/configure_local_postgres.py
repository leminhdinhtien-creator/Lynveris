"""Manual masked local admin input; never persist/log the administrator password.

Creates a dedicated runtime role and migrates with the administrator connection.
Does not change PostgreSQL authentication, existing roles, or existing application rows.
"""

import argparse
import json
import re
import secrets
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from alembic import command
from alembic.config import Config
from lynveris.config import Settings
from psycopg import sql
from sqlalchemy import URL, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / ".verification" / "postgres-setup.json"


def configure(username, password):
    env_path = ROOT / ".env"
    admin_url = URL.create(
        "postgresql+psycopg",
        username=username,
        password=password,
        host="127.0.0.1",
        port=5432,
        database="lynveris",
    )
    engine = create_engine(admin_url, poolclass=NullPool, connect_args={"connect_timeout": 5})
    if env_path.exists():
        runtime = make_url(Settings().database_url)
        if (
            runtime.get_backend_name() != "postgresql"
            or runtime.host not in {"127.0.0.1", "localhost"}
            or runtime.database != "lynveris"
            or runtime.port not in {None, 5432}
        ):
            raise ValueError("Cấu hình hiện tại trỏ tới cơ sở dữ liệu khác.")
        # Verify login and role identity before using the administrator connection.
        app_engine = create_engine(runtime, poolclass=NullPool)
        with app_engine.connect() as connection:
            role = connection.scalar(text("select current_user"))
        with engine.begin() as connection:
            if "alembic_version" not in inspect(connection).get_table_names():
                raise ValueError("Thiếu lịch sử migration trong database local.")
            config = Config(str(ROOT / "backend" / "alembic.ini"))
            config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            connection.connection.driver_connection.execute(
                sql.SQL("GRANT SELECT, INSERT ON public.link_reports TO {}").format(
                    sql.Identifier(role)
                )
            )
            revision = connection.scalar(text("select version_num from alembic_version"))
        with app_engine.connect() as connection:
            connection.execute(text("select 1 from public.link_reports limit 1"))
        STATUS.write_text(
            json.dumps({"status": "ready", "database": "lynveris", "revision": revision}),
            encoding="utf-8",
        )
        return
    role = "lynveris_app"
    app_password = secrets.token_urlsafe(40)
    with engine.begin() as connection:
        tables = inspect(connection).get_table_names()
        if "research_events" in tables and "alembic_version" not in tables:
            raise ValueError(
                "Có bảng research_events chưa có lịch sử migration; dừng để đối chiếu, không ghi đè."
            )
        if connection.execute(
            text("select 1 from pg_roles where rolname=:role"), {"role": role}
        ).scalar():
            role += "_" + secrets.token_hex(4)
        # PostgreSQL receives a SCRAM verifier, never the plaintext runtime password in DDL.
        driver = connection.connection.driver_connection
        verifier = driver.pgconn.encrypt_password(
            app_password.encode(), role.encode(), b"scram-sha-256"
        ).decode()
        driver.execute(
            sql.SQL(
                "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}"
            ).format(sql.Identifier(role), sql.Literal(verifier))
        )
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        driver.execute(
            sql.SQL("GRANT CONNECT ON DATABASE lynveris TO {}").format(sql.Identifier(role))
        )
        driver.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
        driver.execute(
            sql.SQL("GRANT SELECT, INSERT, DELETE ON TABLE public.research_events TO {}").format(
                sql.Identifier(role)
            )
        )
        driver.execute(
            sql.SQL("GRANT SELECT, INSERT ON TABLE public.link_reports TO {}").format(
                sql.Identifier(role)
            )
        )
        revision = connection.execute(text("select version_num from alembic_version")).scalar_one()
    engine.dispose()
    app_url = URL.create(
        "postgresql+psycopg",
        username=role,
        password=app_password,
        host="127.0.0.1",
        port=5432,
        database="lynveris",
    )
    runtime = create_engine(app_url, poolclass=NullPool)
    with runtime.connect() as connection:
        assert connection.execute(text("select current_database()")).scalar_one() == "lynveris"
        assert (
            connection.execute(
                text("select rolsuper from pg_roles where rolname=current_user")
            ).scalar_one()
            is False
        )
        connection.execute(text("select 1 from research_events limit 1"))
    runtime.dispose()
    env_path.write_text(
        "# Local only. Administrator password is never stored.\n"
        f"LYNVERIS_DATABASE_URL='{app_url.render_as_string(hide_password=False)}'\n"
        "LYNVERIS_AUTO_CREATE_DEV_DATABASE=false\n"
        "# Preserve existing rows during this local verification session.\n"
        "LYNVERIS_RETENTION_CLEANUP_ENABLED=false\n",
        encoding="utf-8",
    )
    # Limit this newly created secret file to this Windows account and SYSTEM.
    import os

    if os.name == "nt":
        sid = (
            subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True)
            .strip()
            .split(",")[-1]
            .strip('"')
        )
        subprocess.run(
            ["icacls", str(env_path), "/inheritance:r", "/grant:r", f"*{sid}:(F)", "*S-1-5-18:(F)"],
            check=True,
            capture_output=True,
        )
    STATUS.write_text(
        json.dumps(
            {
                "status": "ready",
                "database": "lynveris",
                "port": 5432,
                "role": role,
                "revision": revision,
            }
        ),
        encoding="utf-8",
    )


def verify_receipt(password, username, receipt_path):
    """Close and remove exactly one Android QA receipt after verifying the production read path."""
    from lynveris.community import receipt
    from lynveris.preview import url_key

    marker, ticket = receipt_path.read_text(encoding="utf-8").splitlines()
    match = re.fullmatch(r"Lynveris-Android-QA-([0-9a-f]{12})", marker)
    if match is None:
        raise ValueError("Tệp kiểm thử thiếu mã của phiên Android.")
    runtime = make_url(Settings().database_url)
    if (
        runtime.host not in {"127.0.0.1", "localhost"}
        or runtime.database != "lynveris"
        or runtime.port not in {None, 5432}
    ):
        raise ValueError("Chỉ dùng cho PostgreSQL Lynveris local.")
    admin = create_engine(runtime.set(username=username, password=password), poolclass=NullPool)
    app = create_engine(runtime, poolclass=NullPool)
    params = dict(
        ticket=ticket, marker=marker, digest=url_key("https://www.iana.org/?qa=" + match[1])
    )
    where = "ticket=:ticket and note=:marker and url_digest=:digest and hostname='www.iana.org'"
    try:
        with admin.begin() as db:
            affected = db.execute(
                text(
                    "update link_reports set status='dismissed', review_note='Phiếu kiểm thử Android' where "
                    + where
                    + " and status in ('pending','dismissed')"
                ),
                params,
            )
            if affected.rowcount != 1:
                raise ValueError("Không tìm thấy đúng phiếu do lượt thử này tạo.")
        if receipt(app, ticket)["status"] != "dismissed":
            raise ValueError("Chưa xác minh được trạng thái đã đóng.")
        with admin.begin() as db:
            deleted = db.execute(
                text("delete from link_reports where " + where + " and status='dismissed'"), params
            )
            if deleted.rowcount != 1:
                raise ValueError("Chưa dọn được phiếu của lượt thử.")
        if receipt(app, ticket) is not None:
            raise ValueError("Phiếu thử vẫn còn tồn tại.")
        (receipt_path.parent / "postgres-verification.json").write_text(
            json.dumps(
                {
                    "database": "lynveris",
                    "table": "link_reports",
                    "revision": "0002",
                    "android_submitted": True,
                    "review_status_read": "dismissed",
                    "qa_record_removed": True,
                }
            ),
            encoding="utf-8",
        )
    finally:
        admin.dispose()
        app.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-receipt", type=Path)
    args = parser.parse_args()
    STATUS.parent.mkdir(exist_ok=True)
    if not args.verify_receipt:
        STATUS.write_text('{"status":"waiting_for_local_password"}', encoding="utf-8")
    window = tk.Tk()
    window.title(
        "Lynveris — Dọn phiếu thử Android"
        if args.verify_receipt
        else "Lynveris — Kết nối PostgreSQL local"
    )
    window.geometry("600x320")
    window.attributes("-topmost", True)
    frame = ttk.Frame(window, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame,
        text="Database: lynveris • 127.0.0.1:5432\nNhập mật khẩu quản trị PostgreSQL trực tiếp tại đây.\nMật khẩu quản trị chỉ dùng trong bộ nhớ, không lưu vào tệp.",
    ).pack(anchor="w", pady=8)
    ttk.Label(frame, text="Tài khoản quản trị").pack(anchor="w")
    username = ttk.Entry(frame)
    username.insert(0, "postgres")
    username.pack(fill="x")
    ttk.Label(frame, text="Mật khẩu (không gửi qua chat)").pack(anchor="w", pady=(8, 0))
    password = ttk.Entry(frame, show="●")
    password.pack(fill="x")
    status = ttk.Label(
        frame,
        text="Đóng, xác minh và dọn duy nhất phiếu Android QA vừa tạo."
        if args.verify_receipt
        else "Cập nhật bảng phản ánh trên PostgreSQL local. Giữ nguyên tài khoản ứng dụng và cấu hình đã lưu.",
        wraplength=550,
    )
    status.pack(anchor="w", pady=12)

    def submit():
        button.configure(state="disabled")
        status.configure(text="Đang kết nối và chạy migrations…")
        window.update_idletasks()
        try:
            if args.verify_receipt:
                verify_receipt(password.get(), username.get().strip(), args.verify_receipt)
            else:
                configure(username.get().strip(), password.get())
        except Exception as exc:
            # Driver messages can contain connection parameters. Show only safe categories.
            message = (
                str(exc)
                if isinstance(exc, ValueError)
                else "Chưa kết nối được. Kiểm tra tài khoản/mật khẩu và quyền quản trị PostgreSQL."
            )
            if not args.verify_receipt:
                STATUS.write_text(
                    json.dumps({"status": "needs_input", "error_type": type(exc).__name__}),
                    encoding="utf-8",
                )
            status.configure(text=message)
            button.configure(state="normal")
        else:
            password.delete(0, "end")
            status.configure(
                text="Đã đối chiếu và dọn phiếu thử Android."
                if args.verify_receipt
                else "Đã chạy migration và xác minh quyền của tài khoản ứng dụng."
            )
            window.after(3000, window.destroy)

    button = ttk.Button(
        frame,
        text="Kiểm tra và dọn phiếu thử" if args.verify_receipt else "Kết nối và cấu hình",
        command=submit,
    )
    button.pack(anchor="e")
    password.focus_set()
    window.bind("<Return>", lambda event: submit())
    window.mainloop()


if __name__ == "__main__":
    main()
