import subprocess
import os
import tarfile
import json
import time
import shutil
import tempfile
import gzip
from typing import List, Dict
from typing import List, Dict

# Configuration (In a real app, this might be config-driven)
# For this MVP, we default to the dummy_repo relative to current dir
# DEFAULT_REPO_ROOT = os.path.abspath(os.path.join(os.getcwd(), "dummy_repo"))
# Configuration (In a real app, this might be config-driven)
# For this MVP, we default to the dummy_repo relative to current dir
DEFAULT_REPO_ROOT = os.getenv("REPO_ROOT", os.path.abspath(os.path.join(os.getcwd(), "dummy_repo")))
ALLOWED_BASE_PATH = "" 
ALLOWED_EXTENSIONS = None # None means all allowed

def get_repo_root():
    return DEFAULT_REPO_ROOT

def run_git_command(command_list, cwd=None):
    """Run a git command and return output."""
    if cwd is None:
        # Navigate up to find the actual git root
        # Assuming REPO_ROOT is .../dummy_repo
        # Git root should be the Docker volume mount or mapped path
        # Safest: Use environment variable or relative path
        cwd = os.getenv("GIT_BASE_DIR", get_repo_root())

    try:
        result = subprocess.run(
            command_list,
            cwd=cwd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        return True, result.stdout
    except subprocess.CalledProcessError as e:
        return False, e.stderr

def sync_repository(commit_message="Auto-commit from Patch Packager"):
    """
    Performs a full sync:
    1. git pull
    2. git add .
    3. git commit
    4. git push
    """
    base_dir = os.getenv("GIT_BASE_DIR", get_repo_root())

    # 1. Pull
    ok, out = run_git_command(["git", "pull"], cwd=base_dir)
    if not ok:
        print(f"Pull failed: {out}")
        # Continue? If pull fails (conflict), we probably shouldn't push.
        # But 'git add' is local.
        # return False, f"Pull failed: {out}"

    # 2. Add
    ok, out = run_git_command(["git", "add", "."], cwd=base_dir)
    if not ok:
        return False, f"Add failed: {out}"

    # 3. Commit (only if there are changes)
    status_ok, status_out = run_git_command(["git", "status", "--porcelain"], cwd=base_dir)
    if status_ok and status_out.strip():
        ok, out = run_git_command(["git", "commit", "-m", commit_message], cwd=base_dir)
        if not ok:
            return False, f"Commit failed: {out}"

    # 4. Push
    ok, out = run_git_command(["git", "push"], cwd=base_dir)
    if not ok:
        return False, f"Push failed: {out}"

    return True, "Sync completed successfully"

def is_safe_path(basedir, path, follow_symlinks=True):
    # resolves symbolic links
    if follow_symlinks:
        return os.path.realpath(path).startswith(os.path.realpath(basedir))
    return os.path.abspath(path).startswith(os.path.abspath(basedir))

def list_available_files(repo_root: str) -> List[str]:
    # Legacy function, kept if needed, but we prefer list_directory for tree
    target_dir = os.path.join(repo_root, ALLOWED_BASE_PATH)
    available_files = []
    
    if not os.path.exists(target_dir):
        return []

    for root, dirs, files in os.walk(target_dir):
        for file in files:
            # If extensions restricted
            if ALLOWED_EXTENSIONS:
                ext = os.path.splitext(file)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    continue
            
            full_path = os.path.join(root, file)
            # Store path relative to repo root for strict referencing
            rel_path = os.path.relpath(full_path, repo_root)
            available_files.append(rel_path)
    
    # Sort for UI consistency
    return sorted(available_files)

def list_directory(repo_root: str, relative_path: str = "") -> Dict:
    """
    Lists directories and files in a specific path relative to repo_root.
    """
    if not relative_path:
        relative_path = ""
        
    full_path = os.path.join(repo_root, relative_path)
    
    if not is_safe_path(repo_root, full_path) or not os.path.exists(full_path) or not os.path.isdir(full_path):
         return {"directories": [], "files": [], "error": "Invalid path"}

    items = os.listdir(full_path)
    directories = []
    files = []
    
    for item in items:
        # Skip hidden files/dirs like .git
        if item.startswith("."):
            continue
            
        item_path = os.path.join(full_path, item)
        if os.path.isdir(item_path):
            directories.append(item)
        else:
            if ALLOWED_EXTENSIONS:
                 ext = os.path.splitext(item)[1].lower()
                 if ext not in ALLOWED_EXTENSIONS:
                     continue
            files.append(item)
            
    return {
        "directories": sorted(directories),
        "files": sorted(files),
        "current_path": relative_path
    }

def search_files(repo_root: str, query: str) -> List[str]:
    """
    Recursively searches for files matching the query (case-insensitive substring).
    Returns list of relative paths.
    """
    matches = []
    query = query.lower()
    
    # Safety
    if not os.path.exists(repo_root):
        return []
        
    for root, dirs, files in os.walk(repo_root):
        # Optional: Skip hidden dirs
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        
        for file in files:
            if query in file.lower():
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, repo_root)
                matches.append(rel_path)
                if len(matches) > 100: # Limit results
                    return matches
    return sorted(matches)

def validate_file_selection(repo_root: str, rel_path: str) -> bool:
    """
    Validates that the file:
    1. Exists inside the repo root
    2. Is inside the allowed subfolder (if any)
    3. Has allowed extension (if restricted)
    4. No path traversal
    """
    full_path = os.path.join(repo_root, rel_path)
    
    # Check 1: Traversal
    if not is_safe_path(repo_root, full_path):
        return False
        
    # Check 2: Extension
    if ALLOWED_EXTENSIONS:
        ext = os.path.splitext(full_path)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            return False
        
    # Check 3: Allowed Base Path
    # Normalize paths
    abs_allowed_base = os.path.join(os.path.abspath(repo_root), ALLOWED_BASE_PATH)
    
    # The file must be within the allowed base path (or subdirectory of it)
    if not os.path.abspath(full_path).startswith(abs_allowed_base):
        return False
        
    return os.path.exists(full_path)

def create_complex_package(repo_root: str, patch_name: str, file_list: List[str], output_dir: str) -> str:
    """
    Creates a complex 'Russian Doll' package structure per requirements.
    Structure:
    [PatchID].tar.gz
        └── [PatchID].tar (Outer)
            └── [PatchID].tar.gz (Inner)
                └── [PatchID].tar (Inner)
                    ├── runtime.tar
                    │   └── runtime/cust/01/INFENG/[sql|scripts]/...
                    └── meta-data.xml
    """
    patch_id = patch_name
    
    # 1. Create Layout Temp Dir
    with tempfile.TemporaryDirectory() as temp_dir:
        # Define Staging Areas
        stage_dir = os.path.join(temp_dir, "stage")
        content_dir = os.path.join(stage_dir, "content") # Root for runtime.tar content
        os.makedirs(content_dir, exist_ok=True)
        
        # 2. Stage Files and maintain relative path "runtime/cust/..."
        # Mappings based on extension
        # .sql -> runtime/cust/01/INFENG/sql/
        # .scr -> runtime/cust/01/INFENG/scripts/
        
        # Based on user example:
        # "Amr.sql is in /runtime/cust/01/INFENG/sql/Amr.sql"
        # "we move the .sql to P_CORE.../runtime/cust/01/INFENG/sql/Amr.sql"
        # Actually, user said:
        # "P_CORE.../runtime/cust/01/INFENG/sql/Amr.sql"
        # BUT the script says: "tar -cvf runtime.tar *" inside the dir produced by copies.
        # And deployment script says "deploy-tars>runtime" and extracts it.
        # We will mirror the TARGET structure requested.
        
        base_target_path = "runtime/cust/01/INFENG"
        
        for rel_path in file_list:
            full_src_path = os.path.join(repo_root, rel_path)
            if not os.path.exists(full_src_path):
                continue
                
            filename = os.path.basename(rel_path)
            ext = os.path.splitext(filename)[1].lower()
            
            sub_folder = "files" # Default fallback
            if ext == ".sql":
                sub_folder = "sql"
            elif ext == ".scr":
                sub_folder = "scripts"
            
            # Construct target path relative to staging root
            # e.g. runtime/cust/01/INFENG/sql/Amr.sql
            target_rel_path = os.path.join(base_target_path, sub_folder, filename)
            abs_target_path = os.path.join(content_dir, target_rel_path)
            
            os.makedirs(os.path.dirname(abs_target_path), exist_ok=True)
            shutil.copy2(full_src_path, abs_target_path)
            
        # 3. Create runtime.tar
        # "tar -cvf runtime.tar *" inside content dir
        runtime_tar_path = os.path.join(stage_dir, "runtime.tar")
        with tarfile.open(runtime_tar_path, "w") as tar:
            # We add everything inside content_dir to the root of the archive
            # arcname="" means we assume content_dir matches desired root?
            # User script: `tar -cvf runtime.tar *` (excludes hidden, includes dirs)
            # If we add content_dir items, they will appear at root.
            # e.g. runtime/cust...
            for item in os.listdir(content_dir):
                item_path = os.path.join(content_dir, item)
                tar.add(item_path, arcname=item)
                
        # 4. Create Meta-data Template
        metadata_path = os.path.join(stage_dir, "meta-data.xml")
        
        def write_metadata(size_val):
            xml_content = f"""<patch-metadata patchId="{patch_id}">
<release-id>BaseVersion</release-id>
<customer>AFREXIM</customer>
<dependency></dependency>
<roll-back>Y</roll-back>
<deploy-tars>runtime</deploy-tars>
<os-type>Linux</os-type>
<tar-size>{size_val}</tar-size>
</patch-metadata>"""
            with open(metadata_path, "w") as f:
                f.write(xml_content)
                
        # Initial write
        write_metadata("123456")
        
        # 5. Create Inner Tar (PID.tar) - First pass for Size
        inner_tar_name = f"{patch_id}.tar"
        inner_tar_path = os.path.join(stage_dir, inner_tar_name)
        
        with tarfile.open(inner_tar_path, "w") as tar:
            tar.add(runtime_tar_path, arcname="runtime.tar")
            tar.add(metadata_path, arcname="meta-data.xml")
            
        # Get Size
        tar_size = os.path.getsize(inner_tar_path)
        
        # 6. Update Metadata
        write_metadata(str(tar_size))
        
        # 7. Re-create Inner Tar (PID.tar) with correct size
        os.remove(inner_tar_path)
        with tarfile.open(inner_tar_path, "w") as tar:
            tar.add(runtime_tar_path, arcname="runtime.tar")
            tar.add(metadata_path, arcname="meta-data.xml")
            
        # 8. Gzip Inner Tar -> PID.tar.gz (Inner)
        inner_targz_name = f"{patch_id}.tar.gz"
        inner_targz_path = os.path.join(stage_dir, inner_targz_name)
        
        # We manually GZIP the .tar file to match script flow `gzip -f $patchId.tar` 
        # (which replaces .tar with .tar.gz usually, or we write new)
        with open(inner_tar_path, 'rb') as f_in:
            with gzip.open(inner_targz_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        
        # 9. Create Outer Tar (PID.tar) containing Inner Tar.gz
        # Script: `tar -cvf $patchId.tar $patchId.tar.gz`
        outer_tar_path = os.path.join(stage_dir, f"{patch_id}_outer.tar") # Temp name
        with tarfile.open(outer_tar_path, "w") as tar:
            tar.add(inner_targz_path, arcname=inner_targz_name)
            
        # 10. Gzip Outer Tar -> Final Output
        # Script: `gzip -f $patchId.tar`
        final_filename = f"{patch_id}.tar.gz"
        final_output_path = os.path.join(output_dir, final_filename)
        
        with open(outer_tar_path, 'rb') as f_in:
            with gzip.open(final_output_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
                
        return final_output_path
