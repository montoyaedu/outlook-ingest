"""Azure Functions v2 (decorator) app.

Two triggers:

* :func:`poll_mailbox` — timer-triggered polling of the configured mailbox.
* :func:`graph_webhook` — HTTP-triggered endpoint for Microsoft Graph change
  notifications. Currently handles validation tokens and forwards notifications
  to the same use case; full subscription lifecycle management is intentionally
  out of scope for the ingestion-only milestone.
"""

from __future__ import annotations

import os
from typing import Any

import azure.functions as func

from outlook_ingest.application.poll import run_poll

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.timer_trigger(
    schedule=os.environ.get("POLL_SCHEDULE", "0 */5 * * * *"),
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True,
)
async def poll_mailbox(timer: func.TimerRequest) -> None:
    """Poll the configured mailbox folder and dispatch events."""
    if timer.past_due:
        # Tracked for SLO monitoring; ingestion still runs.
        pass
    await run_poll()


@app.route(route="graph/notifications", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
async def graph_webhook(req: func.HttpRequest) -> func.HttpResponse:
    """Accept Graph change-notifications.

    Graph sends a ``validationToken`` query parameter on subscription creation;
    we MUST echo it back as ``text/plain``. For real notifications we kick off
    a poll — actually reading the changed message ids is the next iteration.
    """
    validation_token = req.params.get("validationToken")
    if validation_token is not None:
        return func.HttpResponse(
            validation_token, status_code=200, mimetype="text/plain"
        )

    try:
        payload: dict[str, Any] = req.get_json()
    except ValueError:
        return func.HttpResponse(status_code=400)

    # The notification body is informational here; ingestion is driven by the poller.
    # See docs/architecture.md for the planned per-notification fast path.
    _ = payload
    await run_poll()
    return func.HttpResponse(status_code=202)
