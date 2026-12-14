"""Community scam reporting, multi-entity lookup, and demo seed store."""

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    create_engine,
    func,
    select,
    update,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from .url_normalize import NotAWebLink, browser_view
from .urls import UrlError, parse_url

CommunityBase = declarative_base()


class ScamReport(CommunityBase):
    __tablename__ = "scam_reports"

    id = Column(String(36), primary_key=True)
    report_code = Column(String(16), nullable=False, unique=True, index=True)
    target_type = Column(String(16), nullable=False, index=True)  # url | bank | phone | social
    target_value = Column(String(1024), nullable=False)
    normalized_key = Column(String(512), nullable=False, index=True)
    domain_key = Column(String(255), nullable=True, index=True)
    bank_name = Column(String(120), nullable=True)
    bank_bin = Column(String(16), nullable=True)
    account_holder = Column(String(160), nullable=True)
    scam_category = Column(String(120), nullable=False)
    loss_amount_vnd = Column(Integer, nullable=False, default=0)
    title = Column(String(240), nullable=False)
    description = Column(Text, nullable=False)
    evidence_image_b64 = Column(Text, nullable=True)
    reporter_alias = Column(String(80), nullable=False, default="Người dùng ẩn danh")
    reporter_token_hash = Column(String(64), nullable=True, index=True)
    ai_review_score = Column(Integer, nullable=False, default=50)
    ai_review_note = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    reviewer_note = Column(String(500), nullable=True)
    confirmations = Column(Integer, nullable=False, default=1)
    is_demo_seed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


class FamilyMember(CommunityBase):
    __tablename__ = "family_members"

    id = Column(String(36), primary_key=True)
    family_code = Column(String(24), nullable=False, index=True)
    member_name = Column(String(80), nullable=False)
    member_role = Column(String(20), nullable=False)  # protected | guardian
    device_token_hash = Column(String(64), nullable=False, index=True)
    joined_at = Column(DateTime(timezone=True), nullable=False)


class FamilyAlert(CommunityBase):
    __tablename__ = "family_alerts"

    id = Column(String(36), primary_key=True)
    family_code = Column(String(24), nullable=False, index=True)
    member_name = Column(String(80), nullable=False)
    alert_kind = Column(String(32), nullable=False)
    verdict = Column(String(20), nullable=False)
    risk_score = Column(Integer, nullable=False)
    target_display = Column(String(255), nullable=False)
    title = Column(String(240), nullable=False)
    detail = Column(Text, nullable=False)
    acknowledged = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)


class DomainScanLog(CommunityBase):
    """Anonymized domain-level scan history (never stores full paths, queries, or user IDs)."""

    __tablename__ = "domain_scan_logs"

    id = Column(String(36), primary_key=True)
    domain_key = Column(String(255), nullable=False, index=True)
    hostname = Column(String(255), nullable=False)
    verdict = Column(String(20), nullable=False)
    risk_score = Column(Integer, nullable=False)
    risk_score_10 = Column(Integer, nullable=False)
    summary = Column(String(360), nullable=False)
    scanned_at = Column(DateTime(timezone=True), nullable=False, index=True)


class UrlFeedback(CommunityBase):
    """A user's "this result is wrong" note on a link check, kept for admin review.

    Approved rows become labelled data for the next model training (see ml/feedback.py);
    they never change a verdict on their own.
    """

    __tablename__ = "url_feedback"

    id = Column(String(36), primary_key=True)
    url = Column(String(1024), nullable=False)
    normalized_key = Column(String(512), nullable=False, index=True)
    domain_key = Column(String(255), nullable=True, index=True)
    user_label = Column(String(10), nullable=False)  # safe | scam
    shown_verdict = Column(String(20), nullable=False)
    shown_score = Column(Integer, nullable=False, default=0)
    note = Column(String(300), nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


def community_engine(url: str):
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args=(
            {"check_same_thread": False}
            if url.startswith("sqlite")
            else {"connect_timeout": 5}
            if url.startswith("postgresql")
            else {}
        ),
    )


def normalize_target(target_type: str, raw_value: str) -> tuple[str, str | None]:
    """Return (normalized_key, optional_domain_key) for consistent scam lookup."""
    cleaned = raw_value.strip()
    if target_type == "bank":
        digits = re.sub(r"[^A-Za-z0-9]", "", cleaned).upper()
        if len(digits) < 5 or len(digits) > 34:
            raise ValueError("Số tài khoản ngân hàng cần từ 5 đến 34 ký tự số/chữ.")
        return digits, None

    if target_type == "phone":
        digits = re.sub(r"\D", "", cleaned)
        if digits.startswith("84") and len(digits) in {10, 11}:
            digits = "0" + digits[2:]
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("Số điện thoại cần từ 8 đến 15 chữ số.")
        return digits, None

    if target_type == "social":
        lowered = cleaned.lower()
        lowered = re.sub(r"^https?://(www\.|m\.)?", "", lowered).rstrip("/")
        if len(lowered) < 3 or len(lowered) > 256:
            raise ValueError("Định danh hoặc đường dẫn mạng xã hội không hợp lệ.")
        return lowered, None

    if target_type == "url":
        # Same reading as the link check, so "hxxps://abc[.]top" and "https://abc.top" share one
        # record and a report cannot dodge a lookup with "\\" or invisible characters.
        try:
            candidate, _ = browser_view(cleaned)
        except NotAWebLink as exc:
            raise ValueError(str(exc)) from None
        try:
            parsed = parse_url(candidate)
            norm_path = parsed.path.rstrip("/") or "/"
            norm_url = f"{parsed.hostname}{norm_path}"
            return norm_url.lower(), (parsed.registered_domain or parsed.hostname).lower()
        except UrlError:
            parts = urlsplit(candidate.lower())
            host = (parts.hostname or cleaned.lower()).rstrip(".")
            if not host or len(host) < 3:
                raise ValueError("Đường dẫn URL không hợp lệ.") from None
            path = parts.path.rstrip("/") or "/"
            return f"{host}{path}", host

    raise ValueError("Loại đối tượng tra cứu không hợp lệ.")


def redact_personal_text(text: str) -> str:
    """Mask accidental emails or 12-digit citizen IDs in reporter narratives."""
    masked = re.sub(
        r"[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "[email-ẩn]",
        text,
    )
    masked = re.sub(r"\b\d{12}\b", "[CCCD-ẩn]", masked)
    return masked.strip()


def hash_reporter_token(token: str | None) -> str | None:
    if not token:
        return None
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


DEMO_SEED_REPORTS = [
    {
        "report_code": "LV-DEMO01",
        "target_type": "url",
        "target_value": "https://hutech-hocbong-sv2026.top/xac-minh",
        "bank_name": None,
        "bank_bin": None,
        "account_holder": None,
        "scam_category": "Giả mạo thương hiệu / trường học / ngân hàng",
        "loss_amount_vnd": 2500000,
        "title": "Trang giả mạo Cổng xét học bổng sinh viên HUTECH thu phí hồ sơ",
        "description": (
            "Đối tượng gửi link trong nhóm chat tân sinh viên mạo danh Phòng Công tác sinh viên "
            "HUTECH, yêu cầu đăng nhập tài khoản đào tạo và đóng phí xét duyệt học bổng 2.500.000đ. "
            "Tên miền thực tế là .top mới tạo, không phải hutech.edu.vn."
        ),
        "reporter_alias": "Sinh viên K24 cảnh báo",
        "ai_review_score": 96,
        "ai_review_note": "Mẫu giả mạo thương hiệu giáo dục điển hình (HUTECH trên TLD .top).",
        "confirmations": 18,
        "hours_ago": 6,
    },
    {
        "report_code": "LV-DEMO02",
        "target_type": "bank",
        "target_value": "109876543210",
        "bank_name": "VietinBank",
        "bank_bin": "970415",
        "account_holder": "NGUYEN VAN BAO",
        "scam_category": "Tuyển CTV / Việc nhẹ lương cao",
        "loss_amount_vnd": 14800000,
        "title": "STK nhận tiền lừa đảo nhiệm vụ chốt đơn hoàn tiền Shopee",
        "description": (
            "Nhóm Telegram dụ làm nhiệm vụ tăng tương tác đơn hàng. Hai đơn đầu hoàn tiền thật "
            "150.000đ, đến đơn thứ 3 báo sai cú pháp bắt nạp thêm 14.800.000đ vào STK VietinBank "
            "109876543210 rồi chặn liên lạc."
        ),
        "reporter_alias": "Người dùng ẩn danh",
        "ai_review_score": 94,
        "ai_review_note": "Khớp kịch bản lừa đảo nhiệm vụ CTV báo lỗi sai nội dung chuyển khoản.",
        "confirmations": 27,
        "hours_ago": 14,
    },
    {
        "report_code": "LV-DEMO03",
        "target_type": "url",
        "target_value": "https://dichvucong-capnhat-vneid.cc/apk",
        "bank_name": None,
        "bank_bin": None,
        "account_holder": None,
        "scam_category": "Giả danh Công an / VNeID / Cơ quan nhà nước",
        "loss_amount_vnd": 45000000,
        "title": "Website giả mạo Cổng Dịch vụ công dụ tải file APK VNeID chứa mã độc",
        "description": (
            "Cuộc gọi tự xưng cán bộ phường báo CCCD bị sai thông tin đồng bộ thuế, gửi link "
            "dichvucong-capnhat-vneid.cc bắt cài ứng dụng giả và cấp quyền Trợ năng để chiếm OTP."
        ),
        "reporter_alias": "Gia đình chú Hùng (Q.Bình Thạnh)",
        "ai_review_score": 98,
        "ai_review_note": "Nguy cơ rất cao: giả mạo dichvucong.gov.vn kết hợp phát tán APK.",
        "confirmations": 42,
        "hours_ago": 26,
    },
    {
        "report_code": "LV-DEMO04",
        "target_type": "phone",
        "target_value": "0949000113",
        "bank_name": None,
        "bank_bin": None,
        "account_holder": None,
        "scam_category": "Giả danh Công an / VNeID / Cơ quan nhà nước",
        "loss_amount_vnd": 0,
        "title": "Số điện thoại giả danh cơ quan điều tra đe dọa khóa tài khoản ngân hàng",
        "description": (
            "Số 0949000113 gọi điện đọc tên tuổi, dọa có liên quan vụ án rửa tiền và yêu cầu "
            "kết bạn Zalo chuyển tiền vào 'tài khoản tạm giữ xác minh'. Đã kịp thời cúp máy và báo cáo."
        ),
        "reporter_alias": "Người dùng ẩn danh",
        "ai_review_score": 91,
        "ai_review_note": "Kịch bản giả danh cơ quan chức năng thao túng tâm lý khẩn cấp.",
        "confirmations": 15,
        "hours_ago": 38,
    },
    {
        "report_code": "LV-DEMO05",
        "target_type": "bank",
        "target_value": "0381009988776",
        "bank_name": "Vietcombank",
        "bank_bin": "970436",
        "account_holder": "TRAN MINH HOANG",
        "scam_category": "Mua bán hàng / Bùng cọc / Back tài khoản",
        "loss_amount_vnd": 3200000,
        "title": "Lừa nhận cọc thuê phòng trọ sinh viên gần ngã tư Hàng Xanh",
        "description": (
            "Đăng ảnh phòng trọ giá rẻ, hối thúc chuyển khoản giữ phòng 3.200.000đ qua mã VietQR "
            "Vietcombank 0381009988776 vì 'có nhiều bạn đang hỏi', nhận tiền xong khóa Zalo."
        ),
        "reporter_alias": "Bạn Ngọc Anh",
        "ai_review_score": 89,
        "ai_review_note": "Chiêu trò đặt cọc nhà trọ sinh viên phổ biến đầu học kỳ.",
        "confirmations": 11,
        "hours_ago": 52,
    },
]


def init_community_db(engine, seed_demo: bool = True):
    CommunityBase.metadata.create_all(engine)
    if not seed_demo:
        return
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        count = db.scalar(select(func.count()).select_from(ScamReport)) or 0
        if count > 0:
            return
        now = datetime.now(timezone.utc)
        for item in DEMO_SEED_REPORTS:
            norm_key, dom_key = normalize_target(item["target_type"], item["target_value"])
            created = now - timedelta(hours=item["hours_ago"])
            db.add(
                ScamReport(
                    id=str(uuid4()),
                    report_code=item["report_code"],
                    target_type=item["target_type"],
                    target_value=item["target_value"],
                    normalized_key=norm_key,
                    domain_key=dom_key,
                    bank_name=item["bank_name"],
                    bank_bin=item["bank_bin"],
                    account_holder=item["account_holder"],
                    scam_category=item["scam_category"],
                    loss_amount_vnd=item["loss_amount_vnd"],
                    title=item["title"],
                    description=item["description"],
                    evidence_image_b64=None,
                    reporter_alias=item["reporter_alias"],
                    reporter_token_hash=None,
                    ai_review_score=item["ai_review_score"],
                    ai_review_note=item["ai_review_note"],
                    status="approved",
                    reviewer_note="Dữ liệu mẫu minh họa đã xác minh phục vụ trình diễn hệ thống.",
                    confirmations=item["confirmations"],
                    is_demo_seed=True,
                    created_at=created,
                    reviewed_at=created + timedelta(minutes=15),
                )
            )
        # Add 1 pending report so Admin Dashboard immediately showcases pending moderation!
        p_norm, p_dom = normalize_target("url", "https://vcb-digibank-xacthuc-otp.xyz/login")
        db.add(
            ScamReport(
                id=str(uuid4()),
                report_code="LV-PEND01",
                target_type="url",
                target_value="https://vcb-digibank-xacthuc-otp.xyz/login",
                normalized_key=p_norm,
                domain_key=p_dom,
                bank_name="Vietcombank",
                bank_bin="970436",
                account_holder=None,
                scam_category="Giả mạo thương hiệu / trường học / ngân hàng",
                loss_amount_vnd=0,
                title="Tin nhắn SMS Brandname giả mạo báo khóa VCB Digibank kèm link lạ",
                description=(
                    "Nhận tin nhắn báo tài khoản VCB đăng nhập thiết bị lạ, bấm thử bằng máy tính "
                    "thấy giao diện đòi mật khẩu và mã Smart OTP trên tên miền .xyz nên gửi cảnh báo."
                ),
                evidence_image_b64=None,
                reporter_alias="Người dùng gửi từ Android",
                reporter_token_hash=None,
                ai_review_score=95,
                ai_review_note=(
                    "AI đề xuất DUYỆT KHẨN: Tên miền chứa từ khóa thương hiệu 'vcb-digibank' + "
                    "'xacthuc-otp' trên đuôi .xyz rủi ro cao."
                ),
                status="pending",
                reviewer_note=None,
                confirmations=1,
                is_demo_seed=True,
                created_at=now - timedelta(minutes=25),
                reviewed_at=None,
            )
        )
        db.commit()


def serialize_report(row: ScamReport, include_evidence: bool = False) -> dict:
    data = {
        "id": row.id,
        "report_code": row.report_code,
        "target_type": row.target_type,
        "target_value": row.target_value,
        "normalized_key": row.normalized_key,
        "domain_key": row.domain_key,
        "bank_name": row.bank_name,
        "bank_bin": row.bank_bin,
        "account_holder": row.account_holder,
        "scam_category": row.scam_category,
        "loss_amount_vnd": row.loss_amount_vnd,
        "title": row.title,
        "description": row.description,
        "has_evidence_image": bool(row.evidence_image_b64),
        "reporter_alias": row.reporter_alias,
        "ai_review_score": row.ai_review_score,
        "ai_review_note": row.ai_review_note,
        "status": row.status,
        "reviewer_note": row.reviewer_note,
        "confirmations": row.confirmations,
        "is_demo_seed": row.is_demo_seed,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    }
    if include_evidence:
        data["evidence_image_b64"] = row.evidence_image_b64
    return data


def lookup_entity(engine, target_type: str, query_value: str, bank_bin: str | None = None) -> dict:
    norm_key, dom_key = normalize_target(target_type, query_value)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        stmt = select(ScamReport).where(ScamReport.status == "approved")
        if target_type == "url" and dom_key:
            stmt = stmt.where(
                (ScamReport.normalized_key == norm_key)
                | ((ScamReport.target_type == "url") & (ScamReport.domain_key == dom_key))
            )
        else:
            stmt = stmt.where(
                (ScamReport.target_type == target_type) & (ScamReport.normalized_key == norm_key)
            )
        rows = list(db.scalars(stmt.order_by(ScamReport.created_at.desc())))

        # Check pending reports count as supplementary early warning signal
        pending_stmt = (
            select(func.count())
            .select_from(ScamReport)
            .where((ScamReport.status == "pending") & (ScamReport.normalized_key == norm_key))
        )
        pending_count = db.scalar(pending_stmt) or 0

    if bank_bin and rows:
        exact_bin = [r for r in rows if not r.bank_bin or r.bank_bin == bank_bin]
        if exact_bin:
            rows = exact_bin

    total_reports = len(rows)
    total_confirmations = sum(r.confirmations for r in rows)
    total_loss = sum(r.loss_amount_vnd for r in rows)
    categories = list(dict.fromkeys(r.scam_category for r in rows))

    if total_reports > 0:
        risk_level = "high"
        risk_score = min(98, 78 + total_reports * 6 + min(14, total_confirmations // 3))
        summary = (
            f"CẢNH BÁO ĐỎ: Đã có {total_reports} hồ sơ cảnh báo được duyệt "
            f"({total_confirmations} lượt xác nhận cộng đồng) đối với thông tin này!"
        )
    elif pending_count > 0:
        risk_level = "caution"
        risk_score = 58
        summary = (
            f"CẦN THẬN TRỌNG: Hiện có {pending_count} phản ánh mới từ người dùng đang chờ "
            "quản trị viên kiểm duyệt cho đối tượng này. Chưa nên giao dịch ngay."
        )
    else:
        risk_level = "no_record"
        risk_score = 12
        summary = (
            "Chưa có hồ sơ tố cáo trong Cơ sở dữ liệu Cộng đồng Lynveris. "
            "Lưu ý: kẻ gian thường xuyên đổi STK/SĐT mới, hãy luôn kiểm tra kỹ người nhận."
        )

    return {
        "target_type": target_type,
        "query": query_value.strip(),
        "normalized_key": norm_key,
        "domain_key": dom_key,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "summary": summary,
        "approved_reports_count": total_reports,
        "pending_reports_count": pending_count,
        "total_confirmations": total_confirmations,
        "total_loss_vnd": total_loss,
        "categories": categories,
        "reports": [serialize_report(r, include_evidence=True) for r in rows[:10]],
    }


def create_scam_report(
    engine,
    *,
    target_type: str,
    target_value: str,
    scam_category: str,
    title: str,
    description: str,
    bank_name: str | None = None,
    bank_bin: str | None = None,
    account_holder: str | None = None,
    loss_amount_vnd: int = 0,
    evidence_image_b64: str | None = None,
    reporter_alias: str | None = None,
    deletion_token: str | None = None,
    ai_review_score: int = 60,
    ai_review_note: str | None = None,
) -> dict:
    norm_key, dom_key = normalize_target(target_type, target_value)
    code = "LV-" + secrets.token_hex(3).upper()
    now = datetime.now(timezone.utc)
    clean_desc = redact_personal_text(description)
    clean_title = redact_personal_text(title)
    alias = (reporter_alias or "").strip() or "Người dùng ẩn danh"
    holder = (account_holder or "").strip().upper() or None

    record = ScamReport(
        id=str(uuid4()),
        report_code=code,
        target_type=target_type,
        target_value=target_value.strip(),
        normalized_key=norm_key,
        domain_key=dom_key,
        bank_name=(bank_name or "").strip() or None,
        bank_bin=(bank_bin or "").strip() or None,
        account_holder=holder,
        scam_category=scam_category.strip(),
        loss_amount_vnd=max(0, int(loss_amount_vnd or 0)),
        title=clean_title[:240],
        description=clean_desc[:4000],
        evidence_image_b64=evidence_image_b64,
        reporter_alias=alias[:80],
        reporter_token_hash=hash_reporter_token(deletion_token),
        ai_review_score=max(0, min(100, int(ai_review_score))),
        ai_review_note=ai_review_note,
        status="pending",
        reviewer_note=None,
        confirmations=1,
        is_demo_seed=False,
        created_at=now,
        reviewed_at=None,
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        db.add(record)
        db.commit()
        db.refresh(record)
    return serialize_report(record, include_evidence=False)


def list_reports(
    engine,
    *,
    status: str = "approved",
    target_type: str | None = None,
    search: str | None = None,
    limit: int = 30,
    include_evidence: bool = False,
) -> dict:
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        stmt = select(ScamReport)
        if status != "all":
            stmt = stmt.where(ScamReport.status == status)
        if target_type and target_type != "all":
            stmt = stmt.where(ScamReport.target_type == target_type)
        if search and search.strip():
            q = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                func.lower(ScamReport.target_value).like(q)
                | func.lower(ScamReport.title).like(q)
                | func.lower(ScamReport.normalized_key).like(q)
                | func.lower(func.coalesce(ScamReport.bank_name, "")).like(q)
                | func.lower(func.coalesce(ScamReport.account_holder, "")).like(q)
            )
        rows = list(db.scalars(stmt.order_by(ScamReport.created_at.desc()).limit(min(limit, 100))))

        approved_total = (
            db.scalar(
                select(func.count()).select_from(ScamReport).where(ScamReport.status == "approved")
            )
            or 0
        )
        pending_total = (
            db.scalar(
                select(func.count()).select_from(ScamReport).where(ScamReport.status == "pending")
            )
            or 0
        )
        total_loss = (
            db.scalar(
                select(func.sum(ScamReport.loss_amount_vnd)).where(ScamReport.status == "approved")
            )
            or 0
        )

    return {
        "stats": {
            "approved_reports": approved_total,
            "pending_reports": pending_total,
            "total_reported_loss_vnd": int(total_loss),
        },
        "items": [serialize_report(r, include_evidence=include_evidence) for r in rows],
    }


def list_my_reports(engine, deletion_token: str) -> list[dict]:
    token_hash = hash_reporter_token(deletion_token)
    if not token_hash:
        return []
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        stmt = (
            select(ScamReport)
            .where(ScamReport.reporter_token_hash == token_hash)
            .order_by(ScamReport.created_at.desc())
            .limit(30)
        )
        rows = list(db.scalars(stmt))
    return [serialize_report(r, include_evidence=False) for r in rows]


def confirm_report(engine, report_id: str) -> dict | None:
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        row = db.get(ScamReport, report_id)
        if not row or row.status != "approved":
            return None
        row.confirmations = (row.confirmations or 1) + 1
        db.commit()
        db.refresh(row)
        return serialize_report(row, include_evidence=True)


def get_report_detail(engine, report_id: str) -> dict | None:
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        row = db.get(ScamReport, report_id)
        if not row:
            return None
        return serialize_report(row, include_evidence=True)


def moderate_report(
    engine, report_id: str, action: str, reviewer_note: str | None = None
) -> dict | None:
    if action not in {"approved", "rejected", "pending"}:
        raise ValueError("Trạng thái duyệt không hợp lệ.")
    now = datetime.now(timezone.utc)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        db.execute(
            update(ScamReport)
            .where(ScamReport.id == report_id)
            .values(
                status=action,
                reviewer_note=(reviewer_note or "").strip()[:500] or None,
                reviewed_at=now if action in {"approved", "rejected"} else None,
            )
        )
        db.commit()
        row = db.get(ScamReport, report_id)
        return serialize_report(row, include_evidence=True) if row else None


def normalize_family_code(code: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-]", "", (code or "").strip()).upper()
    # Anyone who knows the code can read the room's members and alerts, so it must be
    # hard to guess: at least 12 letters/digits (the app generates GD + 10 random chars).
    if len(re.sub(r"[^A-Z0-9]", "", cleaned)) < 12 or len(cleaned) > 24:
        raise ValueError(
            "Mã Phòng Gia Đình cần ít nhất 12 chữ cái/số, tối đa 24 ký tự. "
            'Hãy bấm "Tạo mã" để có mã ngẫu nhiên (VD: GD-7KQ2M-X9TPA).'
        )
    return cleaned


def join_family_room(
    engine,
    *,
    family_code: str,
    member_name: str,
    member_role: str,
    deletion_token: str,
) -> dict:
    code = normalize_family_code(family_code)
    name = (member_name or "").strip()[:80]
    if len(name) < 2:
        raise ValueError("Hãy nhập tên hiển thị trong gia đình (VD: Mẹ Lan, Minh Tiến).")
    if member_role not in {"protected", "guardian"}:
        raise ValueError("Vai trò thành viên không hợp lệ.")
    tok_hash = hash_reporter_token(deletion_token) or secrets.token_hex(16)
    now = datetime.now(timezone.utc)

    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        existing = db.scalar(
            select(FamilyMember).where(
                (FamilyMember.family_code == code) & (FamilyMember.device_token_hash == tok_hash)
            )
        )
        if existing:
            existing.member_name = name
            existing.member_role = member_role
            existing.joined_at = now
        else:
            db.add(
                FamilyMember(
                    id=str(uuid4()),
                    family_code=code,
                    member_name=name,
                    member_role=member_role,
                    device_token_hash=tok_hash,
                    joined_at=now,
                )
            )
        db.commit()
    return get_family_dashboard(engine, code)


def record_family_sos_alert(
    engine,
    *,
    family_code: str | None,
    member_name: str | None,
    alert_kind: str,
    verdict: str,
    risk_score: int,
    target_display: str,
    title: str,
    detail: str,
) -> dict | None:
    if not family_code or risk_score < 50:
        return None
    try:
        code = normalize_family_code(family_code)
    except ValueError:
        return None
    m_name = (member_name or "").strip()[:80] or "Người thân trong gia đình"
    now = datetime.now(timezone.utc)
    alert = FamilyAlert(
        id=str(uuid4()),
        family_code=code,
        member_name=m_name,
        alert_kind=alert_kind,
        verdict=verdict,
        risk_score=int(risk_score),
        target_display=(target_display or "")[:240],
        title=(title or "")[:240],
        detail=(detail or "")[:1000],
        acknowledged=False,
        created_at=now,
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return {
            "id": alert.id,
            "family_code": alert.family_code,
            "member_name": alert.member_name,
            "risk_score": alert.risk_score,
            "title": alert.title,
        }


def get_family_dashboard(engine, family_code: str) -> dict:
    code = normalize_family_code(family_code)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        members = list(
            db.scalars(
                select(FamilyMember)
                .where(FamilyMember.family_code == code)
                .order_by(FamilyMember.joined_at.asc())
            )
        )
        alerts = list(
            db.scalars(
                select(FamilyAlert)
                .where(FamilyAlert.family_code == code)
                .order_by(FamilyAlert.created_at.desc())
                .limit(30)
            )
        )
    unread_count = sum(1 for a in alerts if not a.acknowledged)
    return {
        "family_code": code,
        "unread_alerts": unread_count,
        "members": [
            {
                "id": m.id,
                "member_name": m.member_name,
                "member_role": m.member_role,
                "joined_at": m.joined_at.isoformat() if m.joined_at else None,
            }
            for m in members
        ],
        "alerts": [
            {
                "id": a.id,
                "member_name": a.member_name,
                "alert_kind": a.alert_kind,
                "verdict": a.verdict,
                "risk_score": a.risk_score,
                "target_display": a.target_display,
                "title": a.title,
                "detail": a.detail,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in alerts
        ],
    }


def acknowledge_family_alert(engine, family_code: str, alert_id: str) -> bool:
    code = normalize_family_code(family_code)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        row = db.get(FamilyAlert, alert_id)
        if not row or row.family_code != code:
            return False
        row.acknowledged = True
        db.commit()
        return True


def record_and_fetch_domain_history(
    engine,
    *,
    domain_key: str,
    hostname: str,
    verdict: str,
    risk_score: int,
    risk_score_10: int,
    summary: str,
) -> list[dict]:
    """Save anonymized domain scan summary and return recent analyses for this domain."""
    dom = (domain_key or hostname or "").strip().lower()[:250]
    if not dom:
        return []
    now = datetime.now(timezone.utc)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        previous = list(
            db.scalars(
                select(DomainScanLog)
                .where(DomainScanLog.domain_key == dom)
                .order_by(DomainScanLog.scanned_at.desc())
                .limit(4)
            )
        )
        entry = DomainScanLog(
            id=str(uuid4()),
            domain_key=dom,
            hostname=(hostname or dom)[:250],
            verdict=verdict,
            risk_score=int(risk_score),
            risk_score_10=int(risk_score_10),
            summary=(summary or "")[:350],
            scanned_at=now,
        )
        db.add(entry)
        db.commit()
        rows = [entry, *previous][:4]
        return [
            {
                "hostname": r.hostname,
                "verdict": r.verdict,
                "risk_score": r.risk_score,
                "risk_score_10": r.risk_score_10,
                "summary": r.summary,
                "scanned_at": r.scanned_at.isoformat() if r.scanned_at else None,
            }
            for r in rows
        ]


FEEDBACK_LABELS = {"safe", "scam"}


def _serialize_feedback(row: UrlFeedback) -> dict:
    return {
        "id": row.id,
        "url": row.url,
        "domain_key": row.domain_key,
        "user_label": row.user_label,
        "shown_verdict": row.shown_verdict,
        "shown_score": row.shown_score,
        "note": row.note,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    }


def create_url_feedback(
    engine,
    *,
    url: str,
    user_label: str,
    shown_verdict: str,
    shown_score: int,
    note: str | None = None,
) -> dict:
    if user_label not in FEEDBACK_LABELS:
        raise ValueError("Nhãn phản hồi phải là 'safe' hoặc 'scam'.")
    norm_key, dom_key = normalize_target("url", url)
    row = UrlFeedback(
        id=str(uuid4()),
        url=url.strip()[:1024],
        normalized_key=norm_key[:512],
        domain_key=(dom_key or "")[:255] or None,
        user_label=user_label,
        shown_verdict=(shown_verdict or "")[:20],
        shown_score=max(0, min(100, int(shown_score or 0))),
        note=redact_personal_text((note or "").strip())[:300] or None,
        status="pending",
        created_at=datetime.now(timezone.utc),
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        db.add(row)
        db.commit()
    return _serialize_feedback(row)


def list_url_feedback(engine, status: str = "pending", limit: int = 80) -> dict:
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        stmt = select(UrlFeedback)
        if status != "all":
            stmt = stmt.where(UrlFeedback.status == status)
        rows = list(db.scalars(stmt.order_by(UrlFeedback.created_at.desc()).limit(min(limit, 200))))
        counts = {
            st: db.scalar(
                select(func.count()).select_from(UrlFeedback).where(UrlFeedback.status == st)
            )
            or 0
            for st in ("pending", "approved", "rejected")
        }
    return {"stats": counts, "items": [_serialize_feedback(r) for r in rows]}


def moderate_url_feedback(engine, feedback_id: str, action: str) -> dict | None:
    if action not in {"approved", "rejected", "pending"}:
        raise ValueError("Trạng thái duyệt không hợp lệ.")
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        row = db.get(UrlFeedback, feedback_id)
        if row is None:
            return None
        row.status = action
        row.reviewed_at = datetime.now(timezone.utc) if action != "pending" else None
        db.commit()
        return _serialize_feedback(row)


def export_training_labels(engine) -> list[dict]:
    """Admin-approved labels for model training: corrections and real (non-demo) URL reports."""
    rows: list[dict] = []
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        for fb in db.scalars(select(UrlFeedback).where(UrlFeedback.status == "approved")):
            rows.append(
                {
                    "url": fb.url,
                    "label": 1 if fb.user_label == "scam" else 0,
                    "observed_at": fb.created_at.isoformat() if fb.created_at else None,
                    "source": "url_feedback",
                    "source_id": fb.id,
                }
            )
        reports = select(ScamReport).where(
            (ScamReport.status == "approved")
            & (ScamReport.target_type == "url")
            & (ScamReport.is_demo_seed.is_(False))
        )
        for rep in db.scalars(reports):
            value = rep.target_value if "://" in rep.target_value else f"https://{rep.target_value}"
            rows.append(
                {
                    "url": value,
                    "label": 1,
                    "observed_at": rep.created_at.isoformat() if rep.created_at else None,
                    "source": "community_report",
                    "source_id": rep.id,
                }
            )
    # One label per URL; an admin-approved correction wins over a report.
    by_url: dict[str, dict] = {}
    for row in rows:
        if row["url"] not in by_url or row["source"] == "url_feedback":
            by_url[row["url"]] = row
    return list(by_url.values())
