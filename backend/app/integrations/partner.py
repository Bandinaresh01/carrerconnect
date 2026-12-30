"""Boundary for a contracted LinkedIn SDK. No default partner client or guessed endpoint."""

from ..auth import limit
from ..db import Record, record, require
from ..services.referrals import sent


def deliver(db, key, *, client=None, consent=False):
    if not client or consent is not True:
        raise ValueError("Manual sending only")
    tenant = db.info.get("tenant", "owner")
    grant = client.verify_authorization(tenant)
    if not all(
        grant.get(flag) is True
        for flag in (
            "partner_approved",
            "invitations_permission",
            "agreement_permits",
            "oauth_valid",
        )
    ):
        raise ValueError("Missing partner authorization")
    row = require(db, Record, key)
    if (
        row.kind != "invitation"
        or row.data.get("manual_only")
        or row.data["state"] != "Pending"
        or len(row.data["message"]) > 200
    ):
        raise ValueError("Invalid invitation")
    member = client.authorized_member_id(tenant, row.data["contact_id"])
    if not member:
        raise ValueError("No verified identifier")
    limit("partner:" + tenant, 5, 3600)
    receipt = client.invite(tenant, member, row.data["message"], idempotency_key=key)
    if not receipt.confirmed:
        raise ValueError("No confirmed invitation")
    record(db, "partner.confirmed", {"id": key})
    return sent(db, key)
