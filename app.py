
import os
import shutil
import subprocess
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

app = FastAPI(
    title="M Studio Audio Separation API",
    version="0.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"service": "M Studio", "status": "online"}

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "M Studio",
        "model": MODEL
    }

@app.post("/separate")
async def separate_audio(file: UploadFile = File(...)):

    if not file.filename:
        raise HTTPException(400, "Arquivo sem nome.")

    suffix = Path(file.filename).suffix.lower()

    allowed = {".mp3", ".wav", ".flac", ".m4a", ".ogg"}

    if suffix not in allowed:
        raise HTTPException(415, "Formato não suportado.")

    job_id = uuid.uuid4().hex
    job_dir = APP_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    input_path = job_dir / f"audio{suffix}"
    output_dir = job_dir / "separated"

    try:
        size = 0

        with input_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                size += len(chunk)

                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(
                        413,
                        f"Arquivo excede {MAX_UPLOAD_MB} MB."
                    )

                out.write(chunk)

        command = [
            "python",
            "-m", "demucs",
            "-n", MODEL,
            "--device", "cpu",
            "--segment", "3",
            "--shifts", "1",
            "--overlap", "0.1",
            "--out", str(output_dir),
            str(input_path),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=3600
        )

        if result.returncode != 0:
            raise RuntimeError(
                (result.stderr or result.stdout or "Erro no Demucs")[-3000:]
            )

        stem_folder = output_dir / MODEL / input_path.stem

        if not stem_folder.exists():
            raise RuntimeError("Faixas separadas não encontradas.")

        archive = job_dir / "m-studio-stems.zip"

        shutil.make_archive(
            str(archive.with_suffix("")),
            "zip",
            stem_folder
        )

        return FileResponse(
            archive,
            media_type="application/zip",
            filename="m-studio-faixas-separadas.zip",
            background=BackgroundTask(
                shutil.rmtree,
                job_dir,
                ignore_errors=True
            )
        )

    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise

    except subprocess.TimeoutExpired:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(504, "Tempo limite de processamento excedido.")

    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            500,
            f"Falha na separação: {str(exc)}"
        )

    finally:
        await file.close()
