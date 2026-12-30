"""Privileged local maintenance. Run only in the trusted application environment."""

from argparse import ArgumentParser

from sqlalchemy import select

from backend.app.config import settings
from backend.app.db import Account, Audit, Session


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("email")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--role", choices=["member", "admin"])
    group.add_argument(
        "--subject", help="Verified OIDC sub from the configured MCP issuer"
    )
    group.add_argument("--unlink", action="store_true")
    args = cli.parse_args()
    with Session.begin() as db:
        user = db.scalar(
            select(Account)
            .filter_by(email=args.email.lower(), verified=True)
            .with_for_update()
        )
        if not user:
            raise SystemExit("No verified account")
        if args.role:
            user.role = args.role
        elif args.unlink:
            user.subject = None
        else:
            if (
                not settings.mcp_issuer
                or not args.subject
                or args.subject == settings.mcp_subject
            ):
                raise SystemExit("Invalid subject or issuer")
            if db.scalar(select(Account).filter_by(subject=args.subject)):
                raise SystemExit("Subject already assigned")
            user.subject = args.subject
        db.add(
            Audit(
                actor=user.id,
                action="operator.role" if args.role else "operator.subject",
            )
        )
    print("Account updated")


if __name__ == "__main__":
    main()
