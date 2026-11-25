from app.main import app
from starlette.testclient import TestClient

client = TestClient(app)

# Test the memberships routes
resp = client.get('/api/v1/memberships/')
print('GET /api/v1/memberships/:', resp.status_code, resp.json())

resp = client.post('/api/v1/memberships/invite', json={'email': 'test@example.com', 'role': 'manager'})
print('POST /api/v1/memberships/invite:', resp.status_code, resp.json())