"""Create an internal pilot account from a trusted interactive terminal."""

import asyncio
import sys
from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.auth import UserCreate, provision_user
from app.core.database import async_session_maker


async def main() -> None:
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for provisioning.")
    email = input("Work email: ").strip()
    password = getpass("Password (12+ characters, at most 72 bytes): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    try:
        account = UserCreate(email=email, password=password)
        async with async_session_maker() as db:
            await provision_user(account, db)
    except ValidationError:
        raise SystemExit("Invalid account details.") from None
    except HTTPException as exc:
        raise SystemExit(str(exc.detail)) from None
    sys.stdout.write("Account created. Sign in with the supplied email.\n")


if __name__ == "__main__":
    asyncio.run(main())
