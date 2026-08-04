"""Tạo tài khoản admin/librarian thủ công (dev-only, không expose qua API).

Usage:
    python -m scripts.create_admin --email a@x.com --password secret123 \
        --display-name "Admin" --role admin
"""

import argparse

from app.auth.local import EmailAlreadyRegistered, LocalAuthProvider
from app.core.db import SessionLocal
from app.models.user import UserRole


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--role", required=True, choices=["admin", "librarian"])
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = LocalAuthProvider().register(
            db,
            email=args.email,
            password=args.password,
            display_name=args.display_name,
            role=UserRole(args.role),
        )
        print(f"Created user id={user.id} email={user.email} role={user.role.value}")
    except EmailAlreadyRegistered:
        print(f"Email already registered: {args.email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
