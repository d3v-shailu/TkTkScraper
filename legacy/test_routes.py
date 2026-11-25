import requests
import json

token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIzMjcwNmIwMC03MmMyLTQwYTctYWQxZS1hNjMyNWYwNDk4MGUiLCJ0ZW5hbnRfaWQiOiI1NTYxMDQxYS1kZThlLTQ3ZjItOWM4MS04MTNlMmJmNWQ4OWIiLCJyb2xlIjoib3duZXIiLCJleHAiOjE3OTUyNzE5NzF9.riM4rRU2MLze7GJSTgMvYJQ_262Y2mlUIUoVaHGgGuY"

headers = {"Authorization": f"Bearer {token}"}

# List content
resp = requests.get("http://localhost:8001/api/v1/content/", headers=headers)
print("List Content Status:", resp.status_code)
print("List Content Body:", resp.json()[:200] if resp.status_code == 200 else resp.text[:200])

# Create content
resp = requests.post("http://localhost:8001/api/v1/content/", 
                     headers=headers,
                     json={"client_id": "1", "source_video_id": "test123", "source_url": "https://example.com/video", "title": "Test Title"})
print("Create Content Status:", resp.status_code)
print("Create Content Body:", resp.json())

# List social accounts
resp = requests.get("http://localhost:8001/api/v1/social-accounts/", headers=headers)
print("List Accounts Status:", resp.status_code)
print("List Accounts Body:", resp.json())