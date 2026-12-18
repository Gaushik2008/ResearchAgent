#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DOMAIN=localhost DEMO_CIDR=127.0.0.1/32 MODEL_PROVIDER_API_KEY=offline-smoke
SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export SECRET_KEY POSTGRES_PASSWORD
project="ra-test-$(openssl rand -hex 6)"
stack() { docker compose --env-file /dev/null -f compose.prod.yml -p "$project" "$@"; }
trap 'stack down -v --remove-orphans' EXIT
stack config -q
stack run --rm --no-deps proxy caddy validate --config /etc/caddy/Caddyfile
if ! stack up --build -d --wait --wait-timeout 240 api worker web; then
  stack logs --tail 50 api worker web | sed -e "s/$POSTGRES_PASSWORD/[redacted]/g" -e "s/$SECRET_KEY/[redacted]/g"
  exit 1
fi
stack exec -T api python - <<'PY'
import asyncio
import httpx
from sqlalchemy import select
from app.models import ResearchRun, ResearchCheckpoint, ResearchTask, User
from app.core.database import async_session_maker
from app.workers.celery_app import celery_app

async def check():
    async with async_session_maker() as db:
        user = User(email="schema@example.org", hashed_password="unused")
        db.add(user)
        await db.flush()
        run = ResearchRun(owner_id=user.id, question="Schema test")
        db.add(run)
        await db.flush()
        db.add(ResearchTask(run_id=run.id, agent_type="web", description="test"))
        db.add(ResearchCheckpoint(run_id=run.id, node_name="test", state_data={}))
        await db.flush()
        assert (await db.scalar(select(ResearchRun))) is not None
        await db.rollback()

asyncio.run(check())
with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/") as client:
    account = dict(email="demo@example.org", password="test-only-password")
    client.post("register", json=account).raise_for_status()
    tokens = client.post("login", data=dict(username=account["email"], password=account["password"])).raise_for_status().json()
    assert client.get("research").status_code == 401
    client.headers["Authorization"] = "Bearer " + tokens["refresh_token"]
    assert client.get("research").status_code == 401
    tokens = client.post("refresh").raise_for_status().json()
    client.headers["Authorization"] = "Bearer " + tokens["access_token"]
    assert client.get("research").raise_for_status().json() == []
inspect = celery_app.control.inspect(timeout=6)
assert any("app.workers.research_tasks.start_research_task" in jobs for jobs in (inspect.registered() or {}).values())
assert any(q["name"] == "research" for queues in (inspect.active_queues() or {}).values() for q in queues)
# Exercise broker delivery without invoking a model or creating a user run.
from uuid import uuid4
probe = celery_app.send_task("app.workers.research_tasks.start_research_task", args=[str(uuid4())])
probe.get(timeout=30)
probe.forget()
PY
