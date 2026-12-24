"""Secure Amazon SNS webhook receiver for SES bounce/complaint feedback and CloudWatch alarms."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.app.core.auth.auth import TenantContext, get_store, require_platform_admin
from backend.app.core.database.storage import ReviewStore
from backend.app.core.email_suppression import (
    get_email_protection_metrics,
    increment_metric,
    list_email_suppressions,
    record_email_suppression,
    remove_email_suppression,
)

logger = logging.getLogger("backend.app.ses_webhooks")

ses_webhook_router = APIRouter(tags=["ses_feedback"])

MAX_SNS_BODY_BYTES = 256 * 1024
MAX_CERT_CACHE_SIZE = 16
_SNS_HOST_RE = re.compile(r"^sns\.[a-z0-9-]+\.amazonaws\.com$")
_CERT_CACHE: Dict[str, bytes] = {}


class SuppressionRemoveRequest(BaseModel):
    email: str
    reason: str = ""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("HTTP redirects are forbidden for SNS URL fetches")


def get_authorized_sns_topic_arn() -> str:
    return os.getenv("SES_FEEDBACK_TOPIC_ARN", "").strip()


def validate_sns_url(raw_url: str, *, require_pem: bool = False) -> str:
    """Validate that an SNS SigningCertURL or SubscribeURL targets an official regional AWS SNS HTTPS host."""
    url = (raw_url or "").strip()
    if not url or len(url) > 2048:
        raise HTTPException(400, "Invalid SNS URL.")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port is not None:
        raise HTTPException(400, "SNS URL must use standard HTTPS without credentials or custom ports.")
    host = (parsed.hostname or "").lower()
    if not _SNS_HOST_RE.match(host):
        raise HTTPException(403, "Unauthorized SNS URL host.")
    if require_pem and not (parsed.path or "").endswith(".pem"):
        raise HTTPException(400, "SNS SigningCertURL must reference a .pem certificate.")
    return url


def _fetch_sns_url(url: str, *, max_bytes: int = 65536) -> bytes:
    """Fetch an SNS certificate or confirmation URL with redirects disabled."""
    opener = urllib.request.build_opener(_NoRedirectHandler())
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "VAJRA-SNS-Verifier/1.0"})
    with opener.open(req, timeout=5) as resp:
        if getattr(resp, "status", 200) >= 300:
            raise ValueError("Unexpected HTTP status from SNS URL")
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SNS response exceeded size limit")
        return data


def get_sns_certificate_pem(cert_url: str) -> bytes:
    """Fetch and cache the validated AWS SNS signing certificate PEM."""
    validated = validate_sns_url(cert_url, require_pem=True)
    cached = _CERT_CACHE.get(validated)
    if cached:
        return cached
    pem = _fetch_sns_url(validated, max_bytes=65536)
    if len(_CERT_CACHE) >= MAX_CERT_CACHE_SIZE:
        _CERT_CACHE.pop(next(iter(_CERT_CACHE)))
    _CERT_CACHE[validated] = pem
    return pem


def build_sns_canonical_message(payload: Dict[str, Any]) -> str:
    """Construct the AWS SNS canonical string-to-sign for SignatureVersion 1 and 2."""
    msg_type = str(payload.get("Type") or "")
    fields: List[Tuple[str, Any]] = []
    if msg_type == "Notification":
        fields.append(("Message", payload.get("Message", "")))
        fields.append(("MessageId", payload.get("MessageId", "")))
        if payload.get("Subject") is not None:
            fields.append(("Subject", payload.get("Subject")))
        fields.append(("Timestamp", payload.get("Timestamp", "")))
        fields.append(("TopicArn", payload.get("TopicArn", "")))
        fields.append(("Type", msg_type))
    elif msg_type in ("SubscriptionConfirmation", "UnsubscribeConfirmation"):
        fields.append(("Message", payload.get("Message", "")))
        fields.append(("MessageId", payload.get("MessageId", "")))
        fields.append(("SubscribeURL", payload.get("SubscribeURL", "")))
        fields.append(("Timestamp", payload.get("Timestamp", "")))
        fields.append(("Token", payload.get("Token", "")))
        fields.append(("TopicArn", payload.get("TopicArn", "")))
        fields.append(("Type", msg_type))
    else:
        raise HTTPException(400, "Unsupported SNS message type.")
    return "".join(f"{k}\n{v}\n" for k, v in fields)


def verify_sns_signature(payload: Dict[str, Any]) -> None:
    """Cryptographically verify AWS SNS Signature (v1 SHA1 or v2 SHA256) against SigningCertURL."""
    sig_version = str(payload.get("SignatureVersion") or "")
    if sig_version not in ("1", "2"):
        increment_metric("invalid_sns_signatures")
        raise HTTPException(401, "Unsupported SNS signature version.")

    sig_b64 = str(payload.get("Signature") or "")
    cert_url = str(payload.get("SigningCertURL") or "")
    if not sig_b64 or not cert_url:
        increment_metric("invalid_sns_signatures")
        raise HTTPException(401, "Missing SNS signature or certificate URL.")

    try:
        pem_bytes = get_sns_certificate_pem(cert_url)
        cert = x509.load_pem_x509_certificate(pem_bytes)
        sig_bytes = base64.b64decode(sig_b64, validate=True)
        canonical = build_sns_canonical_message(payload).encode("utf-8")
        algo = hashes.SHA256() if sig_version == "2" else hashes.SHA1()
        cert.public_key().verify(sig_bytes, canonical, padding.PKCS1v15(), algo)
    except HTTPException:
        raise
    except Exception:
        increment_metric("invalid_sns_signatures")
        logger.warning("Rejected SNS webhook with invalid cryptographic signature")
        raise HTTPException(401, "Invalid SNS signature.")


def _classify_notification(inner: Dict[str, Any]) -> str:
    if "AlarmName" in inner:
        return "cloudwatch_alarm"
    ev = str(inner.get("eventType") or inner.get("notificationType") or "other").strip().lower()
    mapping = {
        "bounce": "ses_bounce",
        "complaint": "ses_complaint",
        "deliverydelay": "ses_delay",
        "reject": "ses_reject",
        "rendering failure": "ses_rendering_failure",
        "delivery": "ses_delivery",
    }
    return mapping.get(ev, "other")


@ses_webhook_router.post("/webhooks/ses/feedback")
async def handle_ses_sns_feedback(
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    """Receive and verify Amazon SNS notifications for SES feedback and CloudWatch alarms."""
    raw_body = await request.body()
    if len(raw_body) > MAX_SNS_BODY_BYTES:
        raise HTTPException(413, "SNS webhook payload too large.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(400, "Invalid JSON payload.")

    if not isinstance(payload, dict):
        raise HTTPException(400, "SNS payload must be a JSON object.")

    msg_type = str(payload.get("Type") or "")
    msg_id = str(payload.get("MessageId") or "").strip()
    topic_arn = str(payload.get("TopicArn") or "").strip()
    if not msg_type or not msg_id or not topic_arn:
        raise HTTPException(400, "Missing required SNS fields.")

    authorized_topic = get_authorized_sns_topic_arn()
    if not authorized_topic:
        raise HTTPException(503, "SES feedback webhook is not configured.")
    if topic_arn != authorized_topic:
        raise HTTPException(403, "Unauthorized SNS TopicArn.")

    verify_sns_signature(payload)

    inner_json: Optional[Dict[str, Any]] = None
    event_category = "subscription_confirmation" if msg_type == "SubscriptionConfirmation" else "other"
    if msg_type == "Notification":
        raw_msg = payload.get("Message")
        if isinstance(raw_msg, dict):
            inner_json = raw_msg
        elif isinstance(raw_msg, str):
            try:
                parsed_inner = json.loads(raw_msg)
                if isinstance(parsed_inner, dict):
                    inner_json = parsed_inner
            except Exception:
                inner_json = None
        if inner_json is not None:
            event_category = _classify_notification(inner_json)

    now = time.time()
    if msg_type == "SubscriptionConfirmation":
        with store._connect() as db:
            if db.execute("SELECT 1 FROM sns_webhook_events WHERE message_id = ?", (msg_id,)).fetchone():
                increment_metric("duplicate_sns_events")
                return {"status": "duplicate", "message_id": msg_id}
        sub_url = validate_sns_url(str(payload.get("SubscribeURL") or ""), require_pem=False)
        try:
            _fetch_sns_url(sub_url, max_bytes=16384)
        except Exception:
            logger.warning("SNS subscription confirmation request failed message_id=%s", msg_id)
            raise HTTPException(502, "Failed to confirm SNS subscription.")
        with store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """
                INSERT OR IGNORE INTO sns_webhook_events (
                    message_id, message_type, topic_arn, event_category, status, processed_at
                ) VALUES (?, ?, ?, ?, 'processed', ?)
                """,
                (msg_id, msg_type, topic_arn, event_category, now),
            )
            db.commit()
        increment_metric("processed_feedback_events")
        return {"status": "confirmed", "message_id": msg_id}

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        cur = db.execute(
            """
            INSERT OR IGNORE INTO sns_webhook_events (
                message_id, message_type, topic_arn, event_category, status, processed_at
            ) VALUES (?, ?, ?, ?, 'processed', ?)
            """,
            (msg_id, msg_type, topic_arn, event_category, now),
        )
        if cur.rowcount == 0:
            db.commit()
            increment_metric("duplicate_sns_events")
            logger.info("Duplicate SNS message ignored message_id=%s", msg_id)
            return {"status": "duplicate", "message_id": msg_id}

        suppressed_count = 0
        if msg_type == "Notification" and inner_json is not None:
            if event_category == "cloudwatch_alarm":
                logger.warning(
                    "CloudWatch alarm notification alarm=%s state=%s",
                    str(inner_json.get("AlarmName") or "")[:80],
                    str(inner_json.get("NewStateValue") or "")[:32],
                )
            elif event_category == "ses_bounce":
                bounce = inner_json.get("bounce") or {}
                b_type = str(bounce.get("bounceType") or "").strip().lower()
                ref = str(bounce.get("feedbackId") or (inner_json.get("mail") or {}).get("messageId") or msg_id)
                if b_type == "permanent":
                    for rec in bounce.get("bouncedRecipients") or []:
                        email_addr = (rec or {}).get("emailAddress") or ""
                        res = record_email_suppression(
                            db, email=email_addr, reason="permanent_bounce", provider="ses", event_reference=ref
                        )
                        if res.get("suppressed"):
                            suppressed_count += 1
                else:
                    logger.info("SES non-permanent bounce received type=%s ref=%s", b_type or "unknown", ref[:64])
            elif event_category == "ses_complaint":
                comp = inner_json.get("complaint") or {}
                ref = str(comp.get("feedbackId") or (inner_json.get("mail") or {}).get("messageId") or msg_id)
                for rec in comp.get("complainedRecipients") or []:
                    email_addr = (rec or {}).get("emailAddress") or ""
                    res = record_email_suppression(
                        db, email=email_addr, reason="complaint", provider="ses", event_reference=ref
                    )
                    if res.get("suppressed"):
                        suppressed_count += 1
            else:
                logger.info("SES feedback event category=%s message_id=%s", event_category, msg_id)

        db.commit()

    increment_metric("processed_feedback_events")
    return {
        "status": "processed",
        "message_id": msg_id,
        "event_category": event_category,
        "suppressed_count": suppressed_count,
    }


@ses_webhook_router.get("/platform/email/suppressions")
async def get_platform_email_suppressions(
    active_only: bool = True,
    limit: int = 100,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """List email suppression records and operational counters for platform admins."""
    with store._connect() as db:
        items = list_email_suppressions(db, active_only=active_only, limit=limit)
    return {"suppressions": items, "metrics": get_email_protection_metrics()}


@ses_webhook_router.post("/platform/email/suppressions/remove")
async def remove_platform_email_suppression(
    req: SuppressionRemoveRequest,
    admin_ctx: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Audited removal of an active email suppression by a platform administrator."""
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        removed = remove_email_suppression(
            db, email=req.email, admin_user_id=admin_ctx.user_id, removal_reason=req.reason
        )
        if not removed:
            db.rollback()
            raise HTTPException(404, "Active suppression record not found for email.")
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, actor_user_id, event_type, reason, created_at)
            VALUES (?, ?, ?, 'email_suppression_removed', ?, ?)
            """,
            (
                f"aud_{int(time.time() * 1000)}_{os.urandom(4).hex()}",
                admin_ctx.tenant_id or "default_business",
                admin_ctx.user_id,
                f"email={req.email.strip().lower()} reason={req.reason[:150]}",
                time.time(),
            ),
        )
        db.commit()
    return {"removed": True, "email": req.email.strip().lower()}
