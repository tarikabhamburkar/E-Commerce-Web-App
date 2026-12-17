
import sqlite3
from getpass import getpass
from werkzeug.security import generate_password_hash

DATABASE = 'ecommerce.db'

username = input("Enter admin username: ").strip()
email = input("Enter admin email: ").strip()
password = getpass("Enter admin password: ")
confirm_password = getpass("Confirm admin password: ")

if not username or not email or not password:
    print("All fields are required!")

elif password != confirm_password:
    print("Passwords do not match!")

else:
    conn = sqlite3.connect(DATABASE)

    try:
        conn.execute(
            '''
            INSERT INTO users (username, email, password, role)
            VALUES (?, ?, ?, 'admin')
            ''',
            (
                username,
                email,
                generate_password_hash(password)
            )
        )

        conn.commit()
        print("Admin account created successfully!")

    except sqlite3.IntegrityError:
        print("This email is already registered.")

    finally:
        conn.close()
