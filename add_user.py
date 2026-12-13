"""Create a reviewer account. Usage: .venv/Scripts/python add_user.py "Full Name" [entry|reviewer] """

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from chemintel import auth

if len(sys.argv) not in (2, 3):
    sys.exit('usage: add_user.py "Full Name" [entry|reviewer]')
password = getpass.getpass("Password (at least 10 characters): ")
if password != getpass.getpass("Repeat password: "):
    sys.exit("The passwords differ.")
try:
    auth.Users(auth.default_path()).add(sys.argv[1], password,
                                        role=sys.argv[2] if len(sys.argv) == 3 else "reviewer")
except ValueError as error:
    sys.exit(str(error))
print("Account created.")
