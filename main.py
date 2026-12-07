from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import edge_tts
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
    try:
        output_file = f"/tmp/{uuid.uuid4()}.mp3"
        communicate = edge_tts.Communicate(text=req.text, voice=req.voice, rate=req.rate)
        await communicate.save(output_file)
        
        if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
            raise Exception("Audio file was not generated.")
            
        return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
