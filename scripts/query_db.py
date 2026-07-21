import psycopg2
import json

try:
    # Intenta conectarse a la bd bluemetrics
    conn = psycopg2.connect("dbname=bluemetrics user=bmuser host=localhost")
    cur = conn.cursor()
    cur.execute("SELECT id FROM nodos LIMIT 50;")
    rows = cur.fetchall()
    
    ids = [row[0] for row in rows]
    
    with open("nodos_ids.json", "w") as f:
        json.dump(ids, f)
        
    print("SUCCESS")
except Exception as e:
    print(f"ERROR: {e}")
