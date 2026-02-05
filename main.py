from fastapi import FastAPI, Request, Depends, Form, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from datetime import datetime
from sqlalchemy.orm import Session
from typing import List

import os
import shutil
import database
import utils

# Initialize DB
database.init_db()

import asyncio

app = FastAPI(title="Local Patch Packager")

# --- Authentication Configuration ---
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")
SESSION_COOKIE_NAME = "patch_packager_auth"

# Custom Exception for Redirecting to Login
class NotAuthenticatedException(Exception):
    pass

@app.exception_handler(NotAuthenticatedException)
async def not_authenticated_exception_handler(request: Request, exc: NotAuthenticatedException):
    return RedirectResponse(url="/login")

# Dependency to check auth
def login_required(request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token or token != "authenticated":
        raise NotAuthenticatedException()
    return True

# Background Sync Loop
@app.on_event("startup")
async def start_background_sync():
    asyncio.create_task(run_periodic_sync())

async def run_periodic_sync():
    while True:
        try:
            print("Auto-syncing repo...")
            success, msg = utils.sync_repository("Auto-commit: Background Sync")
            if success:
                print(f"Sync Success: {msg}")
            else:
                print(f"Sync Failed: {msg}")
        except Exception as e:
            print(f"Sync Exception: {e}")
        
        # Wait 5 minutes
        await asyncio.sleep(300)

@app.post("/sync")
async def manual_sync(authenticated: bool = Depends(login_required)):
    """Manual trigger for sync"""
    try:
        success, msg = utils.sync_repository("Manual Sync Trigger")
        if not success:
             raise HTTPException(status_code=500, detail=f"Sync Failed: {msg}")
        return {"status": "success", "message": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def is_patch_blocked(patch: database.Patch, db: Session) -> bool:
    # A patch is blocked if there is any OLDER patch that is NOT DEPLOYED.
    older_undeployed = db.query(database.Patch).filter(
        database.Patch.created_at < patch.created_at,
        database.Patch.status != "DEPLOYED"
    ).first()
    return older_undeployed is not None


# Directory setup
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
PACKAGES_DIR = os.path.join(BASE_DIR, "packages")

if not os.path.exists(PACKAGES_DIR):
    os.makedirs(PACKAGES_DIR)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# Dependency
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

    
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(key=SESSION_COOKIE_NAME, value="authenticated")
        return response
    else:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid Credentials"})

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patches = db.query(database.Patch).order_by(database.Patch.created_at.desc()).all()
    
    # Pre-process source label for display
    # Logic:
    # - INC... -> ServiceNow
    # - SAMN... or P_CORE_S + digits... -> Samanage
    # - Else -> Other
    
    import re
    samanage_pattern = re.compile(r"P_CORE_S[A-Z]*\d+_")
    
    for p in patches:
        if "INC" in p.name:
            p.source_label = "ServiceNow"
        elif samanage_pattern.search(p.name):
            p.source_label = "Samanage"
        else:
            p.source_label = "Other"
            
    return templates.TemplateResponse("index.html", {"request": request, "patches": patches})

@app.post("/patches/create")
async def create_patch(ticket_number: str = Form(...), ticket_type: str = Form(...), description: str = Form(""), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    # 1. Constants
    PREFIX = "P_CORE_"
    SUFFIX = "_cust"
    TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"
    
    # Target Ticket Part Length = 10 chars.
    # Total ID = 27 (fixed) + 10 (ticket) = 37 chars.

    # 2. Generate Timestamp
    timestamp = datetime.now().strftime(TIMESTAMP_FORMAT)

    # 3. Process Input based on Dropdown
    ticket_clean = ticket_number.strip().upper()
    ticket_part = ""

    if ticket_type == "ServiceNow":
        # Target: INC + 7 digits
        # Remove 'INC' if user typed it, then process numbers
        nums = ticket_clean.replace("INC", "").strip()
        
        # Enforce 7 chars for numbers
        if len(nums) > 7:
            nums = nums[:7] # Truncate
        else:
            nums = nums.zfill(7) # Pad
            
        ticket_part = f"INC{nums}"

    elif ticket_type == "Samanage":
        # Target: SAMN + 6 digits
        # User should verify numbers only, but we sanitize just in case.
        # Remove any non-digit chars? Or just take what we get?
        # Let's assume input is digits.
        digits = "".join(filter(str.isdigit, ticket_clean))
        
        # Enforce 6 chars for digits
        if len(digits) > 6:
            digits = digits[:6] # Truncate
        else:
            digits = digits.zfill(6) # Pad
            
        ticket_part = f"SAMN{digits}"
    
    else:
        # Fallback (Should typically not happen with dropdown)
        # Default to raw truncation/padding to 10
        if len(ticket_clean) > 10:
             ticket_part = ticket_clean[:10]
        else:
             ticket_part = ticket_clean.ljust(10, '0')

    # 4. Construct Patch ID
    patch_name = f"{PREFIX}{ticket_part}_{timestamp}{SUFFIX}"
    
    new_patch = database.Patch(name=patch_name, description=description)
    db.add(new_patch)
    db.commit()
    return RedirectResponse(url=f"/patches/{new_patch.id}", status_code=303)

@app.get("/patches/{patch_id}", response_class=HTMLResponse)
async def view_patch(request: Request, patch_id: int, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    
    # 1. Check for blocking patches (older and not deployed)
    blocking_patches = db.query(database.Patch).filter(
        database.Patch.id < patch_id,
        database.Patch.status != "DEPLOYED"
    ).all()
    
    is_blocked = len(blocking_patches) > 0
    
    # 2. Check for File Conflicts
    # Find all files currently staged in OTHER undeployed patches
    active_patches = db.query(database.Patch).filter(
        database.Patch.status != "DEPLOYED",
        database.Patch.id != patch_id
    ).all()
    
    file_conflicts = {} # { 'filename': 'Patch Name (ID)' }
    for p in active_patches:
        for f in p.files:
            file_conflicts[f.file_path] = f"{p.name} (#{p.id})"

    repo_root = utils.get_repo_root()
    available_files = utils.list_available_files(repo_root)
    
    return templates.TemplateResponse("patch_detail.html", {
        "request": request, 
        "patch": patch, 
        "available_files": available_files,
        "is_blocked": is_blocked,
        "blocking_patches": blocking_patches,
        "file_conflicts": file_conflicts
    })

@app.post("/patches/{patch_id}/deploy")
async def deploy_patch(patch_id: int, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
        
    # if is_patch_blocked(patch, db):
    #     raise HTTPException(status_code=400, detail="Patch is blocked by older undeployed patches.")
        
    patch.status = "DEPLOYED"
    db.commit()
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

@app.post("/patches/{patch_id}/delete")
async def delete_patch(patch_id: int, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")

    # Delete associated files logic if needed (optional for now, cascading usually handles DB)
    # If we want to clean up physical files, we would do it here.
    # For now, just delete the DB record.
    db.delete(patch)
    db.commit()

    return RedirectResponse(url="/", status_code=303)


@app.post("/patches/{patch_id}/add_file")
async def add_file_to_patch(patch_id: int, file_path: str = Form(...), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
        
    repo_root = utils.get_repo_root()
    if not utils.validate_file_selection(repo_root, file_path):
        # In a real app, flash a message, for now just 400
        raise HTTPException(status_code=400, detail="Invalid file selection")
        
    # Check if file already in patch
    existing = db.query(database.PatchFile).filter_by(patch_id=patch_id, file_path=file_path).first()
    if existing:
         return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

    # Check for CONFLICT: Is this file in another OPEN patch?
    conflict = db.query(database.PatchFile).join(database.Patch).filter(
        database.PatchFile.file_path == file_path,
        database.Patch.status != "DEPLOYED",
        database.Patch.id != patch_id
    ).first()
    
    if conflict:
        # Get patch name for error message
        conflict_patch = db.query(database.Patch).filter(database.Patch.id == conflict.patch_id).first()
        patch_name = conflict_patch.name if conflict_patch else f"#{conflict.patch_id}"
        raise HTTPException(status_code=400, detail=f"File '{file_path}' is already in use by undeployed patch: {patch_name}")
         
    # Add to end
    max_order = db.query(database.func.max(database.PatchFile.order_index)).filter_by(patch_id=patch_id).scalar() or 0
    new_file = database.PatchFile(patch_id=patch_id, file_path=file_path, order_index=max_order + 1)
    db.add(new_file)
    db.commit()
    
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

@app.post("/patches/{patch_id}/remove_file")
async def remove_file_from_patch(patch_id: int, file_id: int = Form(...), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    file_record = db.query(database.PatchFile).filter_by(id=file_id, patch_id=patch_id).first()
    if file_record:
        db.delete(file_record)
        db.commit()
        # Optionally re-normalize order, but not strictly necessary if we just sort by order_index
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

@app.post("/patches/{patch_id}/reorder")
async def reorder_files(patch_id: int, file_id: int = Form(...), direction: str = Form(...), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch_files = db.query(database.PatchFile).filter_by(patch_id=patch_id).order_by(database.PatchFile.order_index).all()
    
    target_idx = -1
    for idx, pf in enumerate(patch_files):
        if pf.id == file_id:
            target_idx = idx
            break
            
    if target_idx == -1:
        return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)
        
    if direction == "up" and target_idx > 0:
        # Swap with previous
        upper = patch_files[target_idx - 1]
        current = patch_files[target_idx]
        upper.order_index, current.order_index = current.order_index, upper.order_index
    elif direction == "down" and target_idx < len(patch_files) - 1:
        # Swap with next
        lower = patch_files[target_idx + 1]
        current = patch_files[target_idx]
        lower.order_index, current.order_index = current.order_index, lower.order_index
        
    db.commit()
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

@app.post("/patches/{patch_id}/generate")
async def generate_package(patch_id: int, request: Request, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
        
    if not patch.files:
         # In a real app we'd flash an error. Here we'll just prevent it and return to page.
         # Or raising 400 is fine too, but staying on page is better UX for MVP.
         # Let's simple raise generic 400 for now as per "minimal" requirements, 
         # or redirect back (requires passing error context which I don't have set up easily without flash).
         raise HTTPException(status_code=400, detail="Cannot generate package with no files.")

    # if is_patch_blocked(patch, db):
    #      raise HTTPException(status_code=400, detail="Cannot generate package. Previous patches must be deployed first.")

    files = [pf.file_path for pf in patch.files]
    # Wait, in model I did: order_by="PatchFile.order_index" ?
    # Let's double check model.
    
    repo_root = utils.get_repo_root()
    try:
        # package_path = utils.create_tar_package(repo_root, patch.name, files, PACKAGES_DIR)
        package_path = utils.create_complex_package(repo_root, patch.name, files, PACKAGES_DIR)
        
        # Auto-Deploy on Generate
        patch.status = "DEPLOYED"
        db.commit()
        
        filename = os.path.basename(package_path)
        return RedirectResponse(url=f"/download/{filename}", status_code=303)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/patches/{patch_id}/upload_file")
async def upload_file(patch_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
        
    repo_root = utils.get_repo_root()
    base_target_dir = os.path.join(repo_root, utils.ALLOWED_BASE_PATH)
    
    # Ensure filename is safe (basic sanitize)
    filename = os.path.basename(file.filename)
    # Check extension
    ext = os.path.splitext(filename)[1].lower()
    if utils.ALLOWED_EXTENSIONS and ext not in utils.ALLOWED_EXTENSIONS:
         raise HTTPException(status_code=400, detail=f"Invalid file extension. Allowed: {utils.ALLOWED_EXTENSIONS}")
    
    file_path = os.path.join(base_target_dir, filename)
    
    # Save file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Get relative path for patch
    rel_path = os.path.relpath(file_path, repo_root)
    
    # Add to patch if not exists
    existing = db.query(database.PatchFile).filter_by(patch_id=patch_id, file_path=rel_path).first()
    if not existing:
        max_order = db.query(database.func.max(database.PatchFile.order_index)).filter_by(patch_id=patch_id).scalar() or 0
        new_file = database.PatchFile(patch_id=patch_id, file_path=rel_path, order_index=max_order + 1)
        db.add(new_file)
        db.commit()
    
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)

@app.post("/patches/{patch_id}/create_file")
async def create_new_file(patch_id: int, filename: str = Form(...), db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    patch = db.query(database.Patch).filter(database.Patch.id == patch_id).first()
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
        
    repo_root = utils.get_repo_root()
    base_target_dir = os.path.join(repo_root, utils.ALLOWED_BASE_PATH)
    
    # Ensure filename has extension .sql or .scr if user forgot
    ext = os.path.splitext(filename)[1].lower()
    if not ext:
        filename += ".sql" # Default to .sql? Or ask user. Let's assume .sql for MVP
        ext = ".sql"
        
    if utils.ALLOWED_EXTENSIONS and ext not in utils.ALLOWED_EXTENSIONS:
         raise HTTPException(status_code=400, detail=f"Invalid file extension. Allowed: {utils.ALLOWED_EXTENSIONS}")
    
    # Sanitize filename (basic)
    filename = os.path.basename(filename)
    file_path = os.path.join(base_target_dir, filename)
    
    if os.path.exists(file_path):
         # If exists, we can use it, but maybe warn? 
         # MVP: Just use it.
         pass
    else:
        # Create empty file
        with open(file_path, "w") as f:
            f.write("")
            
    # Get relative path for patch
    rel_path = os.path.relpath(file_path, repo_root)
    
    # Add to patch
    existing = db.query(database.PatchFile).filter_by(patch_id=patch_id, file_path=rel_path).first()
    if not existing:
        max_order = db.query(database.func.max(database.PatchFile.order_index)).filter_by(patch_id=patch_id).scalar() or 0
        new_file = database.PatchFile(patch_id=patch_id, file_path=rel_path, order_index=max_order + 1)
        db.add(new_file)
        db.commit()
        
    return RedirectResponse(url=f"/patches/{patch_id}", status_code=303)


def get_active_conflicts(db: Session, current_patch_id: int = -1) -> dict:
    # Returns dict: { 'file/path': 'Patch Name (#ID)' }
    active_patches = db.query(database.Patch).filter(
        database.Patch.status != "DEPLOYED",
        database.Patch.id != current_patch_id
    ).all()
    
    conflicts = {}
    for p in active_patches:
        for f in p.files:
            conflicts[f.file_path] = f"{p.name} (#{p.id})"
    return conflicts

@app.get("/files/browse")
async def browse_files(path: str = "", db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    repo_root = utils.get_repo_root()
    data = utils.list_directory(repo_root, path)
    if "error" in data:
         raise HTTPException(status_code=400, detail=data["error"])
    
    # Enrich files with conflict status
    # Note: We don't know the current patch context here (browse is global-ish in current API design), 
    # BUT the UI calls it from a patch context. 
    # However, the current API `browse_files` doesn't take `patch_id`. 
    # For now, we show ALL active usage. The UI can handle "if used by ME, it's fine" logic?
    # Actually, if used by ME, it shouldn't be addable anyway (duplicate).
    # So checking ALL active, non-deployed patches is safest. 
    
    conflicts = get_active_conflicts(db)
    
    enriched_files = []
    for f in data["files"]:
        # Construct relative path to match DB
        # utils.list_directory returns filenames in the directory `path`
        # if path is empty, rel_path is f. If path is "subdir", rel_path is "subdir/f"
        rel_path = os.path.join(path, f).replace("\\", "/") # Ensure forward slashes
        
        conflict_info = conflicts.get(rel_path, None)
        
        enriched_files.append({
            "name": f,
            "path": rel_path,
            "conflict": conflict_info
        })
        
    data["files"] = enriched_files
    return data

@app.get("/files/search")
async def search_files_api(query: str, db: Session = Depends(get_db), authenticated: bool = Depends(login_required)):
    repo_root = utils.get_repo_root()
    if not query or len(query) < 2:
        return []
    
    results = utils.search_files(repo_root, query)
    # results is list of rel_paths
    
    conflicts = get_active_conflicts(db)
    
    enriched = []
    for rel_path in results:
        conflict_info = conflicts.get(rel_path, None)
        enriched.append({
            "name": os.path.basename(rel_path),
            "path": rel_path,
            "conflict": conflict_info
        })
        
    return enriched


@app.get("/files/edit", response_class=HTMLResponse)
async def edit_file(request: Request, path: str, authenticated: bool = Depends(login_required)):
    repo_root = utils.get_repo_root()
    if not utils.validate_file_selection(repo_root, path):
         raise HTTPException(status_code=400, detail="Invalid file path")
         
    full_path = os.path.join(repo_root, path)
    with open(full_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    return templates.TemplateResponse("editor.html", {
        "request": request,
        "path": path,
        "content": content,
        "filename": os.path.basename(path)
    })

@app.post("/files/save")
async def save_file(path: str = Form(...), content: str = Form(...), authenticated: bool = Depends(login_required)):
    repo_root = utils.get_repo_root()
    if not utils.validate_file_selection(repo_root, path):
         raise HTTPException(status_code=400, detail="Invalid file path")
         
    full_path = os.path.join(repo_root, path)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)
        
    # Ideally should define where to go back. For now, history.back() in JS or just simple response
    return HTMLResponse("<script>window.history.go(-2);</script>") # Go back to patch detail? Or stay? 
    # Actually, probably better to redirect to dashboard or something known. 
    # But since we don't know which patch we came from easily without passing it...
    # Let's fix this later. For now, a simple "Saved" page with a link.
    # return HTMLResponse("Saved! <a href='javascript:history.back()'>Go back</a>")

@app.get("/download/{filename}")
async def download_package(filename: str, authenticated: bool = Depends(login_required)):
    file_path = os.path.join(PACKAGES_DIR, filename)
    if os.path.exists(file_path):
         return FileResponse(file_path, filename=filename, media_type='application/x-tar')
    raise HTTPException(status_code=404, detail="Package not found")

if __name__ == "__main__":
    import uvicorn
    # In a real scenario, host should be localhost
    import uvicorn
    # In a real scenario, host should be localhost
    uvicorn.run(app, host="0.0.0.0", port=8000)
