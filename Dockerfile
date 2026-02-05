# Use an official Python runtime as a parent image
# Using bullseye (Debian 11) for maximum stability and compatibility
FROM python:3.11-slim-bullseye

# Install system dependencies including git
RUN apt-get update && apt-get install -y \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set the working directory in the container
WORKDIR /app

# Copy the requirements file into the container at /app
COPY requirements.txt .

# Install any needed packages specified in requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the current directory contents into the container at /app
COPY . .

# Make port 8000 available to the world outside this container
EXPOSE 8000

# Run commands
# We expect the repo to be mounted at /app/repo or similar, but for now 
# the logic in utils.py expects 'dummy_repo' inside /app or configured via env var.
# We will use an environment variable to point to the mount.

# Define environment variable
ENV REPO_ROOT=/app/dummy_repo
ENV GIT_BASE_DIR=/app/dummy_repo

# Run app.py when the container launches
CMD ["python", "main.py"]
