import sys
from faster_whisper import WhisperModel

PATH: str = '/app/data/recordings'

def transcribe(audio_file: str):
    # Можно выбрать device="cuda" если есть GPU
    model = WhisperModel("small", device="cpu", compute_type="int8")

    segments, info = model.transcribe(f"{PATH}{audio_file}")
    print(f"Detected language: {info.language} (prob={info.language_probability:.2f})")
    for segment in segments:
        print(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python transcribe.py <audio_file>")
        sys.exit(1)
    transcribe(sys.argv[1])
