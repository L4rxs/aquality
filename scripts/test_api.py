import requests

token_res = requests.post("http://localhost:8000/api/v1/auth/login", data={"username": "admin", "password": "CambiaEstaContrasena2025!"})
token = token_res.json().get("access_token")

res1 = requests.get("http://localhost:8000/api/v1/alertas", headers={"Authorization": f"Bearer {token}"})
data = res1.json()
print("Alertas type:", type(data))
if isinstance(data, dict):
    print("Keys:", data.keys())
    print("detail:", data.get("detail", "none"))
elif isinstance(data, list):
    print("Length:", len(data))
