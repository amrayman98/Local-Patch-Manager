#!/bin/bash

# Configuration
# The path where the Repo will be cloned (Git Root)
# Updated to use the user's specific path
BASE_DIR="/home/backend/docker/AFREXIM_APPL"
HOST_REPO_DIR="$BASE_DIR/Patching_App"
HOST_DATA_DIR="$BASE_DIR/Patching_App_Data"

# Token from user
GIT_TOKEN="YOUR_TOKEN_HERE"
REPO_URL="https://github.com/africanexportimportbank/cbs-orchestration.git"

# Save the current directory (Tool Dir)
SCRIPT_DIR=$(pwd)

# 1. Prepare Directories
echo "Preparing directories..."
mkdir -p "$HOST_REPO_DIR"
mkdir -p "$HOST_DATA_DIR"

# 2. Clone/Update Repo
if [ ! -d "$HOST_REPO_DIR/.git" ]; then
    echo "Cloning repository to $HOST_REPO_DIR..."
    # Clone directly into the target dir (must be empty or use .)
    git clone "https://$GIT_TOKEN@github.com/africanexportimportbank/cbs-orchestration.git" "$HOST_REPO_DIR" || {
        echo "Clone failed. Directory might not be empty. Trying git init/pull..."
        cd "$HOST_REPO_DIR"
        git init
        git remote add origin "https://$GIT_TOKEN@github.com/africanexportimportbank/cbs-orchestration.git"
        git fetch
        git checkout -t origin/CBS-PROD || git checkout CBS-PROD
    }
else
    echo "Repository exists at $HOST_REPO_DIR. Updating..."
    cd "$HOST_REPO_DIR"
    git fetch origin
    git checkout CBS-PROD || git checkout -b CBS-PROD origin/CBS-PROD
    git pull origin CBS-PROD
fi

# 3. Build Docker Image
echo "Building Docker image..."
# Go back to the script directory where Dockerfile is
cd "$SCRIPT_DIR"
docker build -t patch-packager:latest .

# 4. Run Container
echo "Starting Container..."
docker stop patch-packager || true
docker rm patch-packager || true

# Mounts:
# 1. Repo -> /app/repo (So git commands work on the host files)
# 2. Data -> /app/data (Persist SQLite DB)
#
# Env:
# REPO_ROOT -> Point to the deep folder inside /app/repo
# GIT_BASE_DIR -> /app/repo
# DB_PATH -> /app/data/patch_man.db

docker run -d \
  --name patch-packager \
  --restart unless-stopped \
  -p 8000:8000 \
  -v "$HOST_REPO_DIR:/app/repo" \
  -v "$HOST_DATA_DIR:/app/data" \
  -e REPO_ROOT="/app/repo" \
  -e GIT_BASE_DIR="/app/repo" \
  -e DB_PATH="/app/data/patch_man.db" \
  -e ADMIN_USERNAME="admin" \
  -e ADMIN_PASSWORD="admin" \
  patch-packager:latest

# Fix for "dubious ownership" error in Git (Container is root, Mount is user)
echo "Configuring safe directory for Git..."
docker exec patch-packager git config --global --add safe.directory /app/repo
docker exec patch-packager git config --global --add safe.directory '*'


echo "Deployment Complete!"
echo "App URL: http://<VM_IP>:8000"
echo "Repo Path (Host): $HOST_REPO_DIR"
echo "Data Path (Host): $HOST_DATA_DIR (Database persisted here)"
