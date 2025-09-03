from faster_whisper import WhisperModel
import os

model = WhisperModel("small")

def transcribe_file(wav_path: str, txt_path: str):
    if not os.path.exists(wav_path):
        print(f"WAV файл {wav_path} не найден")
        return
    segments, _ = model.transcribe(wav_path)
    with open(txt_path, "w", encoding="utf-8") as f:
        for segment in segments:
            f.write(segment.text + "\n")
    print(f"Транскрипция записана в {txt_path}")

if __name__ == "__main__":
    wav_path = os.path.join("data/recordings", "meeting.wav")
    txt_path = os.path.join("data/recordings", "meeting.txt")
    transcribe_file(wav_path, txt_path)
