import requests

# The URL of your local API
url = "http://127.0.0.1:8000/extract-bill-data"

# A sample image URL from the hackathon data
payload = {
    "document": "https://hackrx.blob.core.windows.net/assets/datathon-IIT/sample_2.png?v=2025-07-05&spr=https&st=2025-11-24T14%3A13%3A22Z&se=2026-11-25T14%3A13%3A00Z&sr=b&sp=r&sig=WFJYfNw0PJdZOpOYlsoAW0XujYGG1x2HSbcDREiFXSU%3D"
}

try:
    print("Sending request to API...")
    response = requests.post(url, json=payload)
    
    if response.status_code == 200:
        print("\n✅ SUCCESS!")
        print(response.json())
    else:
        print(f"\n❌ FAILED: {response.status_code}")
        print(response.text)
except Exception as e:
    print(f"\n❌ ERROR: Could not connect to API. Is 'python main.py' running?")
    print(e)