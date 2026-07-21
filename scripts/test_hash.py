from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
hash_str = "$2b$12$CkeGfAdVbshcFpXU5ctSweyFg5qzNpwBxjvPzSQPYfg.XYwqjqnUq"

passwords_to_test = ["admin", "admin123", "password", "123456", "admin2024", "admin2025"]

for p in passwords_to_test:
    if pwd_context.verify(p, hash_str):
        print(f"Match found: {p}")
        break
else:
    print("No match found")
