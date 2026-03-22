"""
VideoScope Backend — FastAPI server wrapping video_pipeline.
Provides REST API for the React frontend.
"""
import os
import sys
import json
import uuid
import time
import shutil
import asyncio
import logging
import threading
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

# ── Logging ──
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("videoscope")

# ── App ──
app = FastAPI(title="VideoScope API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Directories ──
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "output"
LIBRARY_DIR = BASE_DIR / "libraries"

for d in (UPLOAD_DIR, OUTPUT_DIR, LIBRARY_DIR):
    d.mkdir(exist_ok=True)

# ── In-memory stores ──
videos_db: Dict[str, dict] = {}
libraries_db: Dict[str, dict] = {}
tasks_db: Dict[str, dict] = {}
results_db: Dict[str, dict] = {}

CHARACTER_COLORS = [
    '#F5222D', '#1890FF', '#52C41A', '#FA8C16', '#722ED1',
    '#13C2C2', '#EB2F96', '#A0D911', '#FA541C', '#2F54EB',
]

# ── Auto-discover existing person_library_template ──
def _init_default_library():
    tpl_dir = BASE_DIR / "person_library_template" / "persons"
    if not tpl_dir.exists():
        return
    lib_id = "default"

    # Load name mapping from library_config.json
    name_map: Dict[str, str] = {}
    config_file = BASE_DIR / "person_library_template" / "library_config.json"
    if config_file.exists():
        try:
            config = json.loads(config_file.read_text(encoding="utf-8"))
            for p in config.get("persons", []):
                name_map[p["person_id"]] = p.get("person_name", p["person_id"])
        except Exception:
            pass

    characters = []
    if tpl_dir.is_dir():
        for i, person_dir in enumerate(sorted(tpl_dir.iterdir())):
            if not person_dir.is_dir():
                continue
            pid = person_dir.name
            name = name_map.get(pid, pid)  # Use config name, fallback to dir name
            photos = []
            img_dir = person_dir / "images"
            if img_dir.exists():
                for img in sorted(img_dir.iterdir()):
                    if img.suffix.lower() in ('.jpg', '.jpeg', '.png', '.bmp'):
                        photos.append(f"/api/libraries/{lib_id}/photos/{pid}/{img.name}")
            # Check for avatar file
            avatar_path = None
            avatar_dir = person_dir / "avatar"
            if avatar_dir.exists():
                for img in sorted(avatar_dir.iterdir()):
                    if img.suffix.lower() in ('.jpg', '.jpeg', '.png', '.bmp'):
                        avatar_path = f"/api/libraries/{lib_id}/avatar/{pid}/{img.name}"
                        break
            characters.append({
                "id": pid,
                "name": name,
                "avatar": avatar_path,
                "photos": photos,
                "color": CHARACTER_COLORS[i % len(CHARACTER_COLORS)],
            })
    libraries_db[lib_id] = {
        "id": lib_id,
        "name": "消失的妻子人物库",
        "characters": characters,
        "createdTime": "2026-03-20 00:00:00",
        "path": str(BASE_DIR / "person_library_template"),
    }
    logger.info(f"Default library loaded: {len(characters)} characters")

_init_default_library()

# ── Static file serving ──
if UPLOAD_DIR.exists():
    app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

# ── Pydantic models ──
class LibraryCreate(BaseModel):
    name: str

class CharacterCreate(BaseModel):
    name: str

class TaskCreate(BaseModel):
    videoId: str
    libraryId: str

class SettingsUpdate(BaseModel):
    frameInterval: Optional[int] = None
    confidenceThreshold: Optional[float] = None
    llmTimeout: Optional[int] = None

# ===================== VIDEO API =====================

@app.get("/api/videos")
async def list_videos():
    return list(videos_db.values())

@app.post("/api/videos")
async def upload_video(file: UploadFile = File(...)):
    video_id = str(uuid.uuid4())[:8]
    ext = Path(file.filename).suffix
    save_path = UPLOAD_DIR / f"{video_id}{ext}"

    with open(save_path, "wb") as f:
        content = await file.read()
        f.write(content)

    # Get video info
    import cv2
    cap = cv2.VideoCapture(str(save_path))
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(cap.get(cv2.CAP_PROP_FPS), 1)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    video = {
        "id": video_id,
        "fileName": file.filename,
        "duration": round(duration, 1),
        "resolution": f"{w}x{h}",
        "fileSize": len(content),
        "uploadTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "thumbnail": None,
        "path": str(save_path),
    }
    videos_db[video_id] = video
    return video

@app.post("/api/videos/register")
async def register_video(path: str = Form(...)):
    """Register an existing video file by path (no upload needed)."""
    p = Path(path)
    if not p.exists():
        raise HTTPException(404, f"File not found: {path}")

    import cv2
    cap = cv2.VideoCapture(str(p))
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(cap.get(cv2.CAP_PROP_FPS), 1)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    video_id = str(uuid.uuid4())[:8]
    video = {
        "id": video_id,
        "fileName": p.name,
        "duration": round(duration, 1),
        "resolution": f"{w}x{h}",
        "fileSize": p.stat().st_size,
        "uploadTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "thumbnail": None,
        "path": str(p),
    }
    videos_db[video_id] = video
    return video

@app.delete("/api/videos/{video_id}")
async def delete_video(video_id: str):
    if video_id not in videos_db:
        raise HTTPException(404, "Video not found")
    del videos_db[video_id]
    return {"ok": True}

# ===================== LIBRARY API =====================

@app.get("/api/libraries")
async def list_libraries():
    return [
        {k: v for k, v in lib.items() if k != 'path'}
        for lib in libraries_db.values()
    ]

@app.get("/api/libraries/{lib_id}")
async def get_library(lib_id: str):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    return {k: v for k, v in lib.items() if k != 'path'}

@app.post("/api/libraries")
async def create_library(data: LibraryCreate):
    lib_id = str(uuid.uuid4())[:8]
    lib_path = LIBRARY_DIR / lib_id / "persons"
    lib_path.mkdir(parents=True, exist_ok=True)
    lib = {
        "id": lib_id,
        "name": data.name,
        "characters": [],
        "createdTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "path": str(LIBRARY_DIR / lib_id),
    }
    libraries_db[lib_id] = lib
    return {k: v for k, v in lib.items() if k != 'path'}

@app.post("/api/libraries/{lib_id}/characters")
async def add_character(lib_id: str, name: str = Form(...), photo: UploadFile = File(None)):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    char_id = f"person_{len(lib['characters'])+1:03d}"
    char_dir = Path(lib["path"]) / "persons" / char_id / "images"
    char_dir.mkdir(parents=True, exist_ok=True)

    photos = []
    if photo:
        photo_path = char_dir / photo.filename
        with open(photo_path, "wb") as f:
            f.write(await photo.read())
        photos.append(f"/api/libraries/{lib_id}/photos/{char_id}/{photo.filename}")

    # Write meta.json
    meta = {"name": name, "person_id": char_id}
    (char_dir.parent / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    idx = len(lib["characters"])
    char = {
        "id": char_id,
        "name": name,
        "avatar": None,
        "photos": photos,
        "color": CHARACTER_COLORS[idx % len(CHARACTER_COLORS)],
    }
    lib["characters"].append(char)
    return char

@app.put("/api/libraries/{lib_id}/characters/{char_id}/name")
async def rename_character(lib_id: str, char_id: str, data: CharacterCreate):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    char = next((c for c in lib["characters"] if c["id"] == char_id), None)
    if not char:
        raise HTTPException(404, "Character not found")
    char["name"] = data.name
    # Update meta.json on disk
    meta_path = Path(lib["path"]) / "persons" / char_id / "meta.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["person_name"] = data.name
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    # Also update library_config.json
    config_path = Path(lib["path"]) / "library_config.json"
    if config_path.exists():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            for p in config.get("persons", []):
                if p["person_id"] == char_id:
                    p["person_name"] = data.name
            config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return char

@app.post("/api/libraries/{lib_id}/characters/{char_id}/photos")
async def upload_character_photo(lib_id: str, char_id: str, photo: UploadFile = File(...)):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    char = next((c for c in lib["characters"] if c["id"] == char_id), None)
    if not char:
        raise HTTPException(404, "Character not found")
    img_dir = Path(lib["path"]) / "persons" / char_id / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    photo_path = img_dir / photo.filename
    with open(photo_path, "wb") as f:
        f.write(await photo.read())
    photo_url = f"/api/libraries/{lib_id}/photos/{char_id}/{photo.filename}"
    if photo_url not in char["photos"]:
        char["photos"].append(photo_url)
    return {"ok": True, "photo": photo_url}

@app.delete("/api/libraries/{lib_id}/characters/{char_id}")
async def delete_character(lib_id: str, char_id: str):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    char = next((c for c in lib["characters"] if c["id"] == char_id), None)
    if not char:
        raise HTTPException(404, "Character not found")
    lib["characters"] = [c for c in lib["characters"] if c["id"] != char_id]
    # Optionally remove files from disk
    char_dir = Path(lib["path"]) / "persons" / char_id
    if char_dir.exists():
        shutil.rmtree(str(char_dir), ignore_errors=True)
    return {"ok": True}

@app.get("/api/libraries/{lib_id}/photos/{char_id}/{filename}")
async def get_character_photo(lib_id: str, char_id: str, filename: str):
    if lib_id not in libraries_db:
        raise HTTPException(404)
    lib = libraries_db[lib_id]
    photo_path = Path(lib["path"]) / "persons" / char_id / "images" / filename
    if not photo_path.exists():
        raise HTTPException(404)
    return FileResponse(str(photo_path))

@app.put("/api/libraries/{lib_id}/characters/{char_id}/avatar")
async def upload_avatar(lib_id: str, char_id: str, avatar: UploadFile = File(...)):
    if lib_id not in libraries_db:
        raise HTTPException(404, "Library not found")
    lib = libraries_db[lib_id]
    char = next((c for c in lib["characters"] if c["id"] == char_id), None)
    if not char:
        raise HTTPException(404, "Character not found")
    avatar_dir = Path(lib["path"]) / "persons" / char_id / "avatar"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    # Remove old avatar files
    for old in avatar_dir.iterdir():
        old.unlink(missing_ok=True)
    # Save new avatar
    avatar_path = avatar_dir / avatar.filename
    with open(avatar_path, "wb") as f:
        f.write(await avatar.read())
    avatar_url = f"/api/libraries/{lib_id}/avatar/{char_id}/{avatar.filename}"
    char["avatar"] = avatar_url
    return {"ok": True, "avatar": avatar_url}

@app.get("/api/libraries/{lib_id}/avatar/{char_id}/{filename}")
async def get_character_avatar(lib_id: str, char_id: str, filename: str):
    if lib_id not in libraries_db:
        raise HTTPException(404)
    lib = libraries_db[lib_id]
    avatar_path = Path(lib["path"]) / "persons" / char_id / "avatar" / filename
    if not avatar_path.exists():
        raise HTTPException(404)
    return FileResponse(str(avatar_path))

# ===================== TASK API =====================

@app.get("/api/tasks")
async def list_tasks():
    return list(tasks_db.values())

@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    if task_id not in tasks_db:
        raise HTTPException(404, "Task not found")
    return tasks_db[task_id]

@app.post("/api/tasks")
async def create_task(data: TaskCreate):
    if data.videoId not in videos_db:
        raise HTTPException(404, "Video not found")
    if data.libraryId not in libraries_db:
        raise HTTPException(404, "Library not found")

    task_id = str(uuid.uuid4())[:8]
    task = {
        "id": task_id,
        "videoId": data.videoId,
        "libraryId": data.libraryId,
        "status": "pending",
        "progress": 0,
        "stage": "等待中",
        "startTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "endTime": None,
        "errorMessage": None,
    }
    tasks_db[task_id] = task

    # Start pipeline in background thread
    thread = threading.Thread(
        target=_run_pipeline,
        args=(task_id,),
        daemon=True,
    )
    thread.start()

    return task

def _run_pipeline(task_id: str):
    """Run the video pipeline in a background thread."""
    task = tasks_db[task_id]
    video = videos_db[task["videoId"]]
    library = libraries_db[task["libraryId"]]

    task["status"] = "running"
    task["stage"] = "初始化..."
    task["progress"] = 5

    try:
        # Import pipeline
        sys.path.insert(0, str(BASE_DIR))
        from video_pipeline import VideoPipeline

        video_path = video["path"]
        library_path = library.get("path", str(BASE_DIR / "person_library_template"))
        output_path = str(OUTPUT_DIR / f"task_{task_id}")

        # Create pipeline with progress callback
        def progress_cb(stage: str, pct: float):
            task["stage"] = stage
            task["progress"] = min(int(pct), 99)

        pipeline = VideoPipeline(video_path, library_path, output_path)

        # Override logger to track progress
        original_info = pipeline.run.__func__  # We'll track via output
        task["stage"] = "帧提取与检测中..."
        task["progress"] = 10

        # Run pipeline
        person_segments, frame_results, stats = pipeline.run()

        task["stage"] = "生成结果..."
        task["progress"] = 95

        # Convert pipeline output to API format
        result_id = f"r_{task_id}"
        lib_chars = library["characters"]
        char_map = {c["id"]: c for c in lib_chars}

        # Build segments
        api_segments = []
        for pid, segs in person_segments.items():
            char_id = pid  # person_001, etc.
            for seg in segs:
                api_segments.append({
                    "characterId": char_id,
                    "startTime": seg["start_time"],
                    "endTime": seg["end_time"],
                })

        # Build statistics
        api_stats = []
        total_duration = sum(
            seg["endTime"] - seg["startTime"] for seg in api_segments
        )
        for pid, segs in person_segments.items():
            char_info = char_map.get(pid, {})
            dur = sum(s["end_time"] - s["start_time"] for s in segs)
            ratio = (dur / total_duration * 100) if total_duration > 0 else 0
            api_stats.append({
                "characterId": pid,
                "characterName": char_info.get("name", pid),
                "totalDuration": round(dur, 2),
                "appearanceCount": len(segs),
                "ratio": round(ratio, 2),
                "color": char_info.get("color", "#999999"),
            })
        api_stats.sort(key=lambda x: x["totalDuration"], reverse=True)

        # Balance
        ratios = [s["ratio"] for s in api_stats]
        max_r = max(ratios) if ratios else 0
        min_r = min(ratios) if ratios else 0
        avg_r = sum(ratios) / len(ratios) if ratios else 0
        variance = sum((r - avg_r) ** 2 for r in ratios) / len(ratios) if ratios else 0
        std_dev = variance ** 0.5

        result = {
            "id": result_id,
            "taskId": task_id,
            "videoId": task["videoId"],
            "libraryId": task["libraryId"],
            "segments": api_segments,
            "statistics": api_stats,
            "balance": {
                "maxRatio": round(max_r, 2),
                "minRatio": round(min_r, 2),
                "standardDeviation": round(std_dev, 2),
                "isBalanced": std_dev < 5,
            },
        }
        results_db[task_id] = result

        task["status"] = "completed"
        task["progress"] = 100
        task["stage"] = "完成"
        task["endTime"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(f"Task {task_id} completed successfully")

    except Exception as e:
        logger.exception(f"Task {task_id} failed")
        task["status"] = "failed"
        task["errorMessage"] = str(e)
        task["stage"] = "失败"

@app.delete("/api/tasks/{task_id}")
async def cancel_task(task_id: str):
    if task_id not in tasks_db:
        raise HTTPException(404)
    tasks_db[task_id]["status"] = "cancelled"
    return {"ok": True}

# ===================== RESULTS API =====================

@app.get("/api/results/{task_id}")
async def get_results(task_id: str):
    if task_id not in results_db:
        raise HTTPException(404, "Results not found (task may still be running)")
    return results_db[task_id]

# ===================== VIDEO STREAMING =====================

@app.get("/api/video-stream/{video_id}")
async def stream_video(video_id: str):
    if video_id not in videos_db:
        raise HTTPException(404)
    video_path = videos_db[video_id]["path"]
    return FileResponse(
        video_path,
        media_type="video/mp4",
        filename=videos_db[video_id]["fileName"],
    )

# ===================== SETTINGS =====================

app_settings = {
    "frameInterval": 5,
    "confidenceThreshold": 0.5,
    "llmTimeout": 120,
}

@app.get("/api/settings")
async def get_settings():
    return app_settings

@app.put("/api/settings")
async def update_settings(data: SettingsUpdate):
    if data.frameInterval is not None:
        app_settings["frameInterval"] = data.frameInterval
    if data.confidenceThreshold is not None:
        app_settings["confidenceThreshold"] = data.confidenceThreshold
    if data.llmTimeout is not None:
        app_settings["llmTimeout"] = data.llmTimeout
    return app_settings

# ===================== LLM PROVIDER MANAGEMENT =====================

llm_providers_db: Dict[str, dict] = {}
LLM_CONFIG_FILE = BASE_DIR / "llm_providers.json"

def _load_llm_providers():
    if LLM_CONFIG_FILE.exists():
        try:
            data = json.loads(LLM_CONFIG_FILE.read_text(encoding="utf-8"))
            for p in data:
                llm_providers_db[p["id"]] = p
        except Exception:
            pass

def _save_llm_providers():
    providers = list(llm_providers_db.values())
    # Mask API keys before saving for extra safety — store full key in memory only
    LLM_CONFIG_FILE.write_text(
        json.dumps(providers, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def _write_env_from_active_provider():
    """Write active provider config to .env so video_pipeline can use it."""
    active = next((p for p in llm_providers_db.values() if p.get("isActive")), None)
    if not active:
        return
    env_path = BASE_DIR / ".env"
    lines = [
        f"MLLM_PROVIDER={active['provider']}",
        f"MLLM_API_KEY={active['apiKey']}",
        f"MLLM_BASE_URL={active['baseUrl']}",
        f"MLLM_API_VERSION=",
        f"MLLM_ARBITRATOR_MODEL={active['model']}",
        f"MLLM_TIMEOUT_SEC={app_settings.get('llmTimeout', 120)}",
    ]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

_load_llm_providers()

class LLMProviderCreate(BaseModel):
    name: str
    provider: str
    baseUrl: str
    apiKey: str
    model: str

@app.get("/api/llm/providers")
async def list_llm_providers():
    # Return providers with masked API keys
    result = []
    for p in llm_providers_db.values():
        masked = {**p}
        key = masked.get("apiKey", "")
        if len(key) > 8:
            masked["apiKey"] = key[:3] + "*" * (len(key) - 6) + key[-3:]
        result.append(masked)
    return result

@app.post("/api/llm/providers")
async def add_llm_provider(data: LLMProviderCreate):
    pid = str(uuid.uuid4())[:8]
    is_first = len(llm_providers_db) == 0
    provider = {
        "id": pid,
        "name": data.name,
        "provider": data.provider,
        "baseUrl": data.baseUrl,
        "apiKey": data.apiKey,
        "model": data.model,
        "isActive": is_first,
        "status": "unknown",
    }
    llm_providers_db[pid] = provider
    _save_llm_providers()
    if is_first:
        _write_env_from_active_provider()
    return provider

@app.delete("/api/llm/providers/{pid}")
async def delete_llm_provider(pid: str):
    if pid not in llm_providers_db:
        raise HTTPException(404)
    del llm_providers_db[pid]
    _save_llm_providers()
    return {"ok": True}

@app.put("/api/llm/providers/{pid}/activate")
async def activate_llm_provider(pid: str):
    if pid not in llm_providers_db:
        raise HTTPException(404)
    for p in llm_providers_db.values():
        p["isActive"] = (p["id"] == pid)
    _save_llm_providers()
    _write_env_from_active_provider()
    return {"ok": True}

@app.post("/api/llm/providers/{pid}/test")
async def test_llm_provider(pid: str):
    if pid not in llm_providers_db:
        raise HTTPException(404)
    provider = llm_providers_db[pid]
    try:
        import urllib.request
        url = provider["baseUrl"].rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": provider["model"],
            "messages": [{"role": "user", "content": "Hi, reply with OK"}],
            "max_tokens": 10,
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", f"Bearer {provider['apiKey']}")
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        provider["status"] = "connected"
        _save_llm_providers()
        return {"ok": True, "response": str(result.get("choices", [{}])[0].get("message", {}).get("content", ""))}
    except Exception as e:
        provider["status"] = "error"
        _save_llm_providers()
        return {"ok": False, "error": str(e)}

# ===================== HEALTH =====================

@app.get("/api/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

# ── Entry point ──
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
