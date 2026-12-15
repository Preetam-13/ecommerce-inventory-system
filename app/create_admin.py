"""Create an admin account:  python -m app.create_admin admin@example.com 'a-strong-password'"""

import sys

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import ADMIN, User
from app.security import hash_password


def main() -> None:
    if len(sys.argv) != 3 or len(sys.argv[2]) < 8:
        sys.exit("Usage: python -m app.create_admin EMAIL PASSWORD  (password: at least 8 characters)")
    email, password = sys.argv[1].lower(), sys.argv[2]
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = ADMIN
        else:
            db.add(User(email=email, password_hash=hash_password(password), role=ADMIN))
        db.commit()
    print(f"{email} is now an admin")


if __name__ == "__main__":
    main()
