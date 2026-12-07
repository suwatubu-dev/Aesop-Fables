from fastapi import FastAPI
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
    output_file = f"/tmp/{uuid.uuid4()}.mp3"
    communicate = edge_tts.Communicate(req.text, req.voice, rate=req.rate)
    await communicate.save(output_file)
    return FileResponse(output_file, media_type="audio/mpeg", filename="voice.mp3")
