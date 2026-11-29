"""Make the value for ADMIN_PASSWORD_HASH (a bcrypt hash of the admin password).

Run:  python tools/make_admin_hash.py
It asks for the password (nothing is shown or saved) and prints the hash to paste into Vercel.
"""
import getpass

import bcrypt

pw = getpass.getpass("Admin password: ")
print("\nADMIN_PASSWORD_HASH=" + bcrypt.hashpw(pw.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode())
