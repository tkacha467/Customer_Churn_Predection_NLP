#!/usr/bin/env python3
"""Idempotent CLI runner for daily subscription reminders and email outbox dispatch."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.core.auth.auth import get_store
from backend.app.core.email_outbox import process_pending_outbox
from backend.app.core.subscriptions import process_subscription_reminders


def main() -> None:
    store = get_store()
    reminders = process_subscription_reminders(store)
    dispatched = process_pending_outbox(store, limit=50)
    print(json.dumps({"reminders_queued": len(reminders), "emails_processed": len(dispatched)}))


if __name__ == "__main__":
    main()
