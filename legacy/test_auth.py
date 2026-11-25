import requests
import json

# Test registration
resp = requests.post("http://localhost:8001/api/v1/auth/register", json={
    "email": "test@example.com",
    "password": "SecurePass123!",
    "full_name": "Test User"
})
print("Register Status:", resp.status_code)
print("Register Body:", resp.json())

# Test login
resp = requests.post("http://localhost:8001/api/v1/auth/login", json={
    "email": "test@example.com",
    "password": "SecurePass123!"
})
print("Login Status:", resp.status_code)
if resp.status_code == 200:
    data = resp.json()
    print("Access Token:", data.get("access_token", "")[:50] + "...")
    print("Agency ID:", data.get("agency_id", ""))
    print("Role:", data.get("role", ""))

# Test protected route (list clients)
resp = requests.get("http://localhost:8001/api/v1/clients/", 
                    headers={"Authorization": f"Bearer {data.get('access_token', '')}"})
print("List Clients Status:", resp.status_code)
print("List Clients Body:", resp.json())