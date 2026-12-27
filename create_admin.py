"""
create_admin.py -- Creates an AMS admin, or resets an existing user's password.

The app has no built-in login, so run this once after setting up the database:

    python create_admin.py

The password is typed in hidden, and only its hash is stored.
"""

import sys
from getpass import getpass

from werkzeug.security import generate_password_hash

from extensions import db
from main import create_app
from models.models import User

MIN_LENGTH = 12


def main():
    username = input("Admin username: ").strip()
    if not username:
        sys.exit("Username can't be empty. Nothing was changed.")

    app = create_app()
    with app.app_context():
        user = User.query.filter_by(username=username).first()
        if user:
            answer = input(f"'{username}' already exists. Reset the password? (y/n): ")
            if answer.strip().lower() != "y":
                sys.exit("Nothing was changed.")

        password = getpass(f"New password (at least {MIN_LENGTH} characters): ")
        if len(password) < MIN_LENGTH:
            sys.exit("Password is too short. Nothing was changed.")
        if password != getpass("Type it again: "):
            sys.exit("Passwords don't match. Nothing was changed.")

        if user:
            user.password_hash = generate_password_hash(password)
        else:
            user = User(
                username=username, password_hash=generate_password_hash(password)
            )
            db.session.add(user)
        db.session.commit()
        print(f"Password saved for '{username}'.")


if __name__ == "__main__":
    main()
