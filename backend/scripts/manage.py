"""Administrative operations run independently from the API."""

import asyncio
from argparse import ArgumentParser
from getpass import getpass

from backend.app.application.security.maintenance import prune, reset_admin
from backend.app.infrastructure.db.database import close_database


async def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("command", choices=["reset-admin", "prune"])
    cmd = parser.parse_args().command
    try:
        if cmd == "prune":
            await prune()
        else:
            password = getpass("New password: ")
            if password != getpass("Confirm: "):
                raise SystemExit("Passwords differ")
            await reset_admin(password)
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
