"""One-time admin bootstrap for a fresh v2 database.

Usage: docker compose exec backend python -m app.seed_admin <username> <password>
Mirrors v1's /setup wizard in spirit (first-run account creation), but as
a script rather than a route until v2 has its own setup page.
"""
import sys

from .auth import hash_password
from .database import SessionLocal
from .models import Person, User


def seed_admin(username: str, password: str) -> None:
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            print('A user already exists - refusing to seed a second admin via this script.')
            sys.exit(1)

        user = User(username=username, password_hash=hash_password(password), is_admin=True)
        db.add(user)
        db.flush()

        person = Person(name=username, linked_user_id=user.id)
        db.add(person)

        db.commit()
        print(f'Created admin user "{username}".')
    finally:
        db.close()


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print('Usage: python -m app.seed_admin <username> <password>')
        sys.exit(1)

    seed_admin(sys.argv[1], sys.argv[2])
