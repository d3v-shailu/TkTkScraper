import requests

# Get a fresh token
resp = requests.post('http://localhost:8001/api/v1/auth/register', json={
    'email': 'test4@example.com',
    'password': 'SecurePass123!',
    'full_name': 'Test User 4'
})
print('Register:', resp.status_code)
token = resp.json().get('access_token', '')
headers = {"Authorization": f"Bearer {token}"}

# Create client
resp = requests.post('http://localhost:8001/api/v1/clients/', 
                     headers=headers,
                     json={"name": "Test Client"})
print('Create Client Status:', resp.status_code)
client_id = resp.json().get('id', '')
print('Client ID:', client_id)

# List accounts
resp = requests.get('http://localhost:8001/api/v1/social-accounts/', headers=headers)
print('List Accounts Status:', resp.status_code)
print('List Accounts Body:', resp.json())

# Create social account
resp = requests.post('http://localhost:8001/api/v1/social-accounts/', 
                     headers=headers,
                     json={"client_id": client_id, "platform": "tiktok", "display_name": "Test TikTok"})
print('Create Account Status:', resp.status_code)
print('Create Account Body:', resp.json())