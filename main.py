from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import edge_tts
from gtts import gTTS
import uuid
import os

app = FastAPI()

class TTSRequest(BaseModel):
    text: str
    voice: str = "th-TH-PremwadeeNeural"
    rate: str = "-5%"

@app.get("/")
def health_check():
    return {"status": "ok"}

@app.post("/tts")
async def generate_tts(req: TTSRequest):
    output_file = f"/tmp/{uuid.uuid4()}.mp3"
    
    # วิธีที่ 1: ลองใช้ edge-tts ก่อน (พร้อมระบบลองใหม่)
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
        pass  # หากถูกบล็อก IP ให้ข้ามไปใช้วิธีที่ 2 ทันที

    # วิธีที่ 2: ใช้ gTTS (Google TTS ภาษาไทย - เสถียรมาก ไม่โดนบล็อก IP บน Render)
    try:
        tts = gTTS(text=req.text, lang='th', slow=False)
        tts.save(output_file)
        if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
            raise Exception("gTTS failed to generate audio.")
        return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
