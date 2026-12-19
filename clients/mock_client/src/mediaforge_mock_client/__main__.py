"""End-to-end scenario: brand -> destination -> topic -> budget -> LLM angle job -> backlog -> usage."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta

from mediaforge_mock_client.client import MediaForgeClient


def run(base_url: str, token: str) -> dict[str, object]:
    c = MediaForgeClient(base_url, token)
    try:
        health = c.health()
        brand = c.create_brand(
            name="Mock Client Brand",
            niche="how machines work",
            audience="global",
            languages=["en"],
            pillars=["machines"],
        )
        dest = c.add_destination(brand["id"], "youtube", "@mock-client")
        topic = c.create_topic(
            brand["id"],
            "How a mechanical watch keeps time",
            evidence=[{"kind": "manual", "component": "audience_fit", "value": 70, "quality": "manual"}],
        )
        period = (datetime.now(UTC) + timedelta(hours=5, minutes=30)).strftime("%Y-%m")  # Asia/Kolkata month
        c.set_budget(period, 100_000)
        job = c.start_angle_job(brand["id"], 3)
        done = c.wait_for_job(job["id"])
        backlog = c.topics(brand["id"])
        usage = c.usage(period)
        return {
            "mode": health["mode"],
            "brand_id": brand["id"],
            "destination_platform": dest["platform"],
            "first_topic_score": topic["score"]["total"],
            "job_status": done["status"],
            "job_stages": [s["status"] for s in done["stages"]],
            "backlog_size": len(backlog),
            "spend_minor": usage["settled"]["amount_minor"],
            "simulated_spend_minor": usage["simulated_settled"]["amount_minor"],
        }
    finally:
        c.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--token", required=True)
    a = p.parse_args()
    result = run(a.base_url, a.token)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["job_status"] == "SUCCEEDED" else 1)


if __name__ == "__main__":
    main()
