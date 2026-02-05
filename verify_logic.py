import urllib.request
import urllib.parse
import sys
import json

BASE_URL = "http://127.0.0.1:8000"

def post(url, data=None):
    if data:
        data = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req) as response:
            return response.geturl(), response.status
    except urllib.error.HTTPError as e:
        return e.url, e.code

def get(url):
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req) as response:
            return response.read().decode('utf-8'), response.status
    except urllib.error.HTTPError as e:
        return e.read().decode('utf-8'), e.code

def test():
    # 1. Create Patch A
    print("Creating Patch A...")
    url, status = post(f"{BASE_URL}/patches/create", data={"name": "Patch A", "description": "First patch"})
    # Redirects to /patches/{id}
    patch_a_id = url.split("/")[-1]
    print(f"Patch A ID: {patch_a_id}")

    # 2. Create Patch B
    print("Creating Patch B...")
    url, status = post(f"{BASE_URL}/patches/create", data={"name": "Patch B", "description": "Second patch"})
    patch_b_id = url.split("/")[-1]
    print(f"Patch B ID: {patch_b_id}")

    # 3. Add a file to Patch B
    file_path = "backend/cust/01/INFENG/script3.sql" # Use forward slashes
    print(f"Adding file to Patch B: {file_path}")
    url, status = post(f"{BASE_URL}/patches/{patch_b_id}/add_file", data={"file_path": file_path})
    
    # 4. Try to generate Patch B (Should be BLOCKED -> 400)
    print("Attempting to generate Patch B (Should fail)...")
    url, status = post(f"{BASE_URL}/patches/{patch_b_id}/generate")
    if status == 400:
        print("SUCCESS: Generation blocked as expected (400).")
    else:
        print(f"FAILURE: Generation returned {status}, expected 400.")
        # sys.exit(1) # Continue to debug if needed

    # 5. Check blocked status text in Patch B HTML
    print("Checking Patch B page for blocked warning...")
    content, status = get(f"{BASE_URL}/patches/{patch_b_id}")
    if "Blocked!" in content:
         print("SUCCESS: Blocked warning found in HTML.")
    else:
         print("FAILURE: Blocked warning NOT found in HTML.")
         # sys.exit(1)

    # 6. Deploy Patch A
    print("Deploying Patch A...")
    url, status = post(f"{BASE_URL}/patches/{patch_a_id}/deploy")
    if status == 200:
        print("Patch A deployed.")
    else:
        print(f"Failed to deploy Patch A: {status}")
        # sys.exit(1)

    # 7. Try to generate Patch B (Should SUCCEED now -> Redirect to download)
    print("Attempting to generate Patch B (Should succeed)...")
    # urllib follows redirects by default, so we might get 200/404 if file exists/not found, or check URL
    url, status = post(f"{BASE_URL}/patches/{patch_b_id}/generate")
    if "/download/" in url:
        print(f"SUCCESS: Generation succeeded, redirected to {url}")
    else:
        print(f"FAILURE: Generation returned {status} at {url}, expected download URL.")

if __name__ == "__main__":
    test()
