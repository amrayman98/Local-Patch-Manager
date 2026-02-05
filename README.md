# Patch Packager - Running Instructions

This application is a self-contained local web app for packaging database scripts.

## Prerequisites

- Python 3.x installed
- Git installed (optional, but assumed for repo context)

## Setup

1. Open a terminal (PowerShell or Command Prompt).
2. Navigate to the project directory:
   ```
   cd C:\Users\aayman\.gemini\antigravity\scratch\patch_packager
   ```
3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

## Running the App

1. Start the server:
   ```
   python main.py
   ```
2. Open your web browser and go to:
   ```
   http://127.0.0.1:8000
   ```

## Usage Guide

### 1. Create a Patch
- On the dashboard, enter a Patch Name (e.g., "DEPLOY-2024-01") and Description.
- Click "Create Patch".

### 2. Add Files
- You will be redirected to the patch detail page.
- The dropdown "Add Files to Patch" lists all valid `.sql` and `.scr` files found in `dummy_repo/backend/cust/01/INFENG/`.
- Select a file and click "Add Selected File".

### 3. Reorder Files
- Files are processed in the order shown.
- Use the ⬆️ (Up) and ⬇️ (Down) arrows to change the execution order.
- This order is enforced in the generated package.

### 4. Generate Package
- Click the green "Generate .tar.gz Package" button.
- The browser will download a file named like `DEPLOY-2024-01_20260128_120000.tar.gz`.

### 5. Verify Content
- Open the `.tar.gz` file (using 7-Zip or similar).
- Verify it contains:
    - The selected scripts (path structure preserved).
    - `MANIFEST.json` describing the patch and file order.

## Testing with your own files
To use your real repository instead of `dummy_repo`:
1. Use the `DEFAULT_REPO_ROOT` variable in `utils.py` or just point the application to the right path if we added a configuration UI (future improvement).
2. For now, you can copy your `backend` folder structure into `dummy_repo` or modify `utils.py` to point to your real git clone path.
