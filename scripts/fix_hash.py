from api.core.database import SessionLocal
from sqlalchemy import text

db = SessionLocal()
db.execute(text('UPDATE usuarios SET hashed_password = :hash WHERE username=:user'), 
           {'hash': '$2b$12$CkeGfAdVbshcFpXU5ctSweyFg5qzNpwBxjvPzSQPYfg.XYwqjqnUq', 'user': 'admin'})
db.commit()
print("Hash updated successfully")
