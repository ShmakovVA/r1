import asyncio
from aiohttp import web
import os
import subprocess
import transcribe

UPLOAD_DIR = "./data/recordings"  # отдельная папка для аудио и транскрипции

os.makedirs(UPLOAD_DIR, exist_ok=True)

async def handle(request):
    reader = await request.content.read()
    filename = os.path.join(UPLOAD_DIR, "meeting.webm")
    with open(filename, "ab") as f:
        f.write(reader)
    return web.Response(text="ok")

async def convert_loop():
    while True:
        webm_file = os.path.join(UPLOAD_DIR, "meeting.webm")
        wav_file = os.path.join(UPLOAD_DIR, "meeting.wav")
        txt_file = os.path.join(UPLOAD_DIR, "meeting.txt")
        if os.path.exists(webm_file):
            subprocess.run([
                "ffmpeg", "-y", "-i",
                webm_file,
                wav_file
            ])
            transcribe.transcribe_file(wav_file, txt_file)
        await asyncio.sleep(10)

app = web.Application()
app.router.add_post("/upload", handle)

loop = asyncio.get_event_loop()
loop.create_task(convert_loop())
web.run_app(app, port=8000)
