import sys
sys.path.insert(0, 'services/api')
import requests
import traceback

try:
    # Get a token
    resp = requests.post('http://localhost:8005/api/v1/auth/register', json={
        'email': 'testpub5@example.com',
        'password': 'SecurePass123!',
        'full_name': 'Test Publish 5'
    })
    token = resp.json().get('access_token', '')
    headers = {'Authorization': f'Bearer {token}'}

    # Create client and content
    resp = requests.post('http://localhost:8005/api/v1/clients/', headers=headers, json={'name': 'Test Pub Client 5'})
    client_id = resp.json().get('id')

    resp = requests.post('http://localhost:8005/api/v1/content/', headers=headers, json={
        'client_id': client_id,
        'source_video_id': 'test014',
        'source_url': 'https://www.tiktok.com/@test/video/14',
        'title': 'Test Publish Content 5'
    })
    content_id = resp.json().get('id')

    # Create social account
    resp = requests.post('http://localhost:8005/api/v1/social-accounts/', headers=headers, json={
        'client_id': client_id,
        'platform': 'tiktok',
        'display_name': 'Test TikTok Account 5'
    })
    account_id = resp.json().get('id')

    # Queue publish
    resp = requests.post(f'http://localhost:8005/api/v1/publishing-jobs/{content_id}', headers=headers, json={'social_account_id': account_id})
    print('Queue Publish Status:', resp.status_code)
    print('Queue Publish Body:', resp.text)
except Exception as e:
    traceback.print_exc()