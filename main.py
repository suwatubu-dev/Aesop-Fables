import os
import shutil
import subprocess
import uuid
from typing import Optional

import edge_tts
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

app = FastAPI()

# เพิ่ม Path ของ FFmpeg ให้ระบบรู้จัก
os.environ["PATH"] += os.pathsep + "/opt/render/project/.render/ffmpeg"


class TTSRequest(BaseModel):
    text: str
    voice: str = "th-TH-PremwadeeNeural"
    rate: str = "-5%"


def cleanup_path(path: str):
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


@app.get("/")
def health_check():
    return {"status": "ok"}


@app.get("/privacy", response_class=HTMLResponse)
def privacy_policy():
    return """
    <!DOCTYPE html>
    <html lang="th">
      <head>
        <meta charset="UTF-8">
        <title>Privacy Policy - นิทานอีสป สอนใจเด็ก</title>
      </head>
      <body style="font-family: sans-serif; max-width: 600px; margin: 40px auto; padding: 20px; line-height: 1.6;">
        <h1>นโยบายความเป็นส่วนตัว (Privacy Policy)</h1>
        <p>แอปพลิเคชันนี้ใช้สำหรับสร้างและเผยแพร่วิดีโอนิทานอีสปเพื่อการศึกษาและความบันเทิงบนเพจ Facebook ของผู้ดูแลระบบเท่านั้น ไม่มีการจัดเก็บ เปิดเผย หรือนำข้อมูลส่วนบุคคลของผู้ใช้งานภายนอกไปใช้ในทางพาณิชย์แต่อย่างใด</p>
        <p>ติดต่อผู้ดูแลระบบ: เพจ นิทานอีสป สอนใจเด็ก</p>
      </body>
    </html>
    """


@app.post("/tts")
async def generate_tts(req: TTSRequest, background_tasks: BackgroundTasks):
    clean_text = " ".join((req.text or "").split()).strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Text is empty")

    output_file = f"/tmp/{uuid.uuid4()}.mp3"
    voice_to_use = (req.voice or "th-TH-PremwadeeNeural").strip()

    try:
        communicate = edge_tts.Communicate(
            text=clean_text,
            voice=voice_to_use,
            rate=req.rate,
        )
        await communicate.save(output_file)

        if not os.path.exists(output_file) or os.path.getsize(output_file) < 500:
            raise RuntimeError("edge-tts returned empty audio")

        background_tasks.add_task(cleanup_path, output_file)
        return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
    except Exception as e:
        cleanup_path(output_file)
        raise HTTPException(status_code=502, detail=f"TTS failed: {e}")


@app.post("/render-video")
async def render_video(
    background_tasks: BackgroundTasks,
    img1: UploadFile = File(...),
    img2: UploadFile = File(...),
    img3: UploadFile = File(...),
    img4: UploadFile = File(...),
    img5: Optional[UploadFile] = File(None),
    img6: Optional[UploadFile] = File(None),
    img7: Optional[UploadFile] = File(None),
    img8: Optional[UploadFile] = File(None),
    img9: Optional[UploadFile] = File(None),
    img10: Optional[UploadFile] = File(None),
    audio: UploadFile = File(...),
):
    job_id = str(uuid.uuid4())
    work_dir = f"/tmp/{job_id}"
    os.makedirs(work_dir, exist_ok=True)

    try:
        uploaded_imgs = [
            u for u in [img1, img2, img3, img4, img5, img6, img7, img8, img9, img10]
            if u is not None and getattr(u, "filename", None)
        ]
        if not uploaded_imgs:
            raise HTTPException(status_code=400, detail="No images uploaded")

        img_paths = []
        for idx, img in enumerate(uploaded_imgs, 1):
            p = f"{work_dir}/img{idx}.jpg"
            content = await img.read()
            if not content:
                continue
            with open(p, "wb") as f:
                f.write(content)
            img_paths.append(p)

        if not img_paths:
            raise HTTPException(status_code=400, detail="Uploaded image files are empty")

        audio_path = f"{work_dir}/audio.mp3"
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Audio file is empty")
        with open(audio_path, "wb") as f:
            f.write(audio_bytes)

        # คำนวณความยาวเสียงพากย์จริง เพื่อหารแบ่งเวลาให้ภาพทุกฉากพอดีกัน
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            audio_path,
        ]
        probe_out = subprocess.check_output(probe_cmd, stderr=subprocess.STDOUT).decode().strip()
        total_duration = max(float(probe_out), 1.0)
        scene_duration = (total_duration + 1.0) / len(img_paths)

        # สร้างไฟล์รายการภาพสำหรับ FFmpeg concat demuxer
        list_file = f"{work_dir}/images.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for p in img_paths:
                f.write(f"file '{p}'\nduration {scene_duration:.4f}\n")
            f.write(f"file '{img_paths[-1]}'\n")

        output_mp4 = f"{work_dir}/final_reel.mp4"

        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-threads", "1",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-i", audio_path,
            "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-r", "24",
            "-c:a", "aac", "-b:a", "96k",
            "-t", f"{total_duration + 1.0:.2f}",
            output_mp4,
        ]
        subprocess.run(ffmpeg_cmd, check=True)

        background_tasks.add_task(cleanup_path, work_dir)
        return FileResponse(output_mp4, media_type="video/mp4", filename="aesop_reel.mp4")
    except HTTPException:
        cleanup_path(work_dir)
        raise
    except Exception as e:
        cleanup_path(work_dir)
        raise HTTPException(status_code=500, detail=str(e))
