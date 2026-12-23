import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

APP_DIR = Path(os.getenv("MSTUDIO_WORKDIR", "/tmp/mstudio"))
APP_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "100"))
MODEL = os.getenv("DEMUCS_MODEL", "htdemucs_6s")

app = FastAPI(title="M Studio Audio Separation API", version="0.1.0")

# During development, this allows the local prototype to call the API.
# In production, replace "*" with the exact app/site origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "M Studio", "model": MODEL}

@app.post("/separate")
async def separate_audio(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Arquivo sem nome.")
    suffix = Path(file.filename).suffix.lower()
    allowed = {".mp3", ".wav", ".flac", ".m4a", ".ogg"}
    if suffix not in allowed:
        raise HTTPException(status_code=415, detail="Formato não suportado. Envie MP3, WAV, FLAC, M4A ou OGG.")
        
    job_id = uuid.uuid4().hex
    job_dir = APP_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    input_path = job_dir / f"audio{suffix}"
    output_dir = job_dir / "separated"

    try:
        size = 0
        with input_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(status_code=413, detail=f"Arquivo excede o limite de {MAX_UPLOAD_MB} MB.")
                out.write(chunk)

        # CPU mode is broadly compatible with low-cost hosts, but may be slow.
        # GPU hosting can be enabled by changing --device cpu to --device cuda.
                command = [
            "python", "-m", "demucs",
            "-n", MODEL,
            "--device", "cpu",
            "--segment", "3",
            "--shifts", "1",
            "--overlap", "0.1",
            "--out", str(output_dir),
            str(input_path),
                ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60 * 60)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Falha no Demucs")[-3000:])

        stem_folder = output_dir / MODEL / input_path.stem
        if not stem_folder.exists():
            raise RuntimeError("O processamento terminou, mas as faixas não foram encontradas.")

        archive = job_dir / "m-studio-stems.zip"
        shutil.make_archive(str(archive.with_suffix("")), "zip", stem_folder)
        return FileResponse(
            archive,
            media_type="application/zip",
            filename="m-studio-faixas-separadas.zip",
            background=BackgroundTask(shutil.rmtree, job_dir, ignore_errors=True),
        )
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    except subprocess.TimeoutExpired:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=504, detail="O processamento demorou mais que o limite do servidor.")
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Não foi possível separar o áudio: {str(exc)}")
    finally:
        await file.close()
