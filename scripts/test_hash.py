"""Verifica si alguna contraseña de la lista coincide con un hash bcrypt (sin passlib)."""
import bcrypt

hash_str = "$2b$12$CkeGfAdVbshcFpXU5ctSweyFg5qzNpwBxjvPzSQPYfg.XYwqjqnUq"

passwords_to_test = ["admin", "admin123", "password", "123456", "admin2024", "admin2025"]

for p in passwords_to_test:
    if bcrypt.checkpw(p.encode("utf-8")[:72], hash_str.encode("utf-8")):
        print(f"Match found: {p}")
        break
else:
    print("No match found")
