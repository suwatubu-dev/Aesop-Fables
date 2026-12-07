from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
import edge_tts
from gtts import gTTS
import subprocess
import uuid
import time
import random
import os

app = FastAPI()

# เพิ่ม Path ของ FFmpeg ให้ระบบรู้จัก
os.environ["PATH"] += os.pathsep + "/opt/render/project/.render/ffmpeg"

class TTSRequest(BaseModel):
    text: str
    voice: str = "th-TH-PremwadeeNeural"
    rate: str = "-5%"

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
async def generate_tts(req: TTSRequest):
    output_file = f"/tmp/{uuid.uuid4()}.mp3"
    
    # วิธีที่ 1: ลองใช้ edge-tts ก่อน
    try:
        communicate = edge_tts.Communicate(
            text=req.text, 
            voice=req.voice, 
            rate=req.rate, 
            max_retries=2, 
            retry_delay=1.0
        )
        await communicate.save(output_file)
        if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
    except Exception:
        pass

    # วิธีที่ 2: แบ่งข้อความเป็นท่อนสั้นๆ แล้วให้ gTTS อ่านทีละท่อน (ลดโอกาสติด 429)
    try:
        chunks = [c.strip() for c in req.text.split(' ') if c.strip()]
        sentences = []
        current = ""
        for word in chunks:
            if len(current) + len(word) < 100:
                current += " " + word
            else:
                sentences.append(current.strip())
                current = word
        if current:
            sentences.append(current.strip())

        with open(output_file, "wb") as f:
            for s in sentences:
                time.sleep(random.uniform(0.8, 1.8))
                tts = gTTS(text=s, lang='th', slow=False)
                tts.write_to_fp(f)

        if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
            raise Exception("gTTS failed to generate audio.")
        return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/render-video")
async def render_video(
    img1: UploadFile = File(...),
    img2: UploadFile = File(...),
    img3: UploadFile = File(...),
    img4: UploadFile = File(...),
    audio: UploadFile = File(...)
):
    job_id = str(uuid.uuid4())
    work_dir = f"/tmp/{job_id}"
    os.makedirs(work_dir, exist_ok=True)
    
    try:
        # บันทึกไฟล์รูปและเสียงลงเครื่องชั่วคราว
        img_paths = []
        for idx, img in enumerate([img1, img2, img3, img4], 1):
            p = f"{work_dir}/img{idx}.jpg"
            with open(p, "wb") as f:
                f.write(await img.read())
            img_paths.append(p)
            
        audio_path = f"{work_dir}/audio.mp3"
        with open(audio_path, "wb") as f:
            f.write(await audio.read())
            
        # คำนวณความยาวเสียงพากย์จริง เพื่อหารแบ่งเวลาให้ภาพทั้ง 4 ฉากพอดีกันเป๊ะ
        probe_cmd = [
            "ffprobe", "-v", "error", 
            "-show_entries", "format=duration", 
            "-of", "default=noprint_wrappers=1:nokey=1", 
            audio_path
        ]
        total_duration = float(subprocess.check_output(probe_cmd).decode().strip())
        scene_duration = (total_duration + 1.0) / 4.0  # เผื่อเวลาท้ายคลิป 1 วินาที
        
        # สร้างไฟล์รายการภาพสำหรับ FFmpeg
        list_file = f"{work_dir}/images.txt"
        with open(list_file, "w") as f:
            for p in img_paths:
                f.write(f"file '{p}'\nduration {scene_duration}\n")
            f.write(f"file '{img_paths[-1]}'\n")
            
        output_mp4 = f"{work_dir}/final_reel.mp4"
        
        # สั่ง FFmpeg รวมภาพ + เสียง เป็นวิดีโอแนวตั้ง HD 720x1280 (ประหยัด RAM 512MB และเรนเดอร์ไว)
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-threads", "1",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-i", audio_path,
            "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-r", "24",
            "-c:a", "aac", "-b:a", "96k",
            "-shortest",
            output_mp4
        ]
        subprocess.run(ffmpeg_cmd, check=True)
        
        return FileResponse(output_mp4, media_type="video/mp4", filename="aesop_reel.mp4")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
