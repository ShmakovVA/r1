import sys
from faster_whisper import WhisperModel

import re
from datetime import datetime

PATH: str = '/app/data/recordings'

def transcribe(audio_file: str) -> str:
    # Можно выбрать device="cuda" если есть GPU
    model = WhisperModel("small", device="cpu", compute_type="int8")

    segments, info = model.transcribe(f"{PATH}{audio_file}")
    print(f"Detected language: {info.language} (prob={info.language_probability:.2f})")

    textfile = f"{PATH}{audio_file}".replace("wav", "txt")
    with open(textfile, "a", encoding="utf-8") as f:
        for segment in segments:
            print(f"[{segment.start:.2f}s .. {segment.end:.2f}s] {segment.text}")
            f.write(f"[{segment.start:.2f}s .. {segment.end:.2f}s] {segment.text}\n")

    return textfile


def merge_phrases_with_speakers(phrases_file: str, timestamps_file: str, output_file: str):
    """
    Объединяет фразы с указанием спикеров на основе временных меток.

    :param phrases_file: путь к файлу с фразами и интервалами [start .. end]
    :param timestamps_file: путь к файлу со спикерами и временными метками
    :param output_file: путь к итоговому файлу
    """
    # --- Загрузка фраз ---
    phrases = []
    with open(phrases_file, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\[(\d+\.\d+)s\s*\.\.\s*(\d+\.\d+)s\]\s*(.*)", line)
            if m:
                start, end, text = float(m[1]), float(m[2]), m[3].strip()
                phrases.append({"start": start, "end": end, "text": text, "speaker": None})

    # --- Загрузка временных меток ---
    timestamps = []
    with open(timestamps_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(" - ")
            ts_str = parts[0]
            speaker = parts[1] if len(parts) > 1 and parts[1].strip() else None
            ts = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S")
            timestamps.append({"time": ts, "speaker": speaker})

    # --- Определяем стартовое время ---
    start_time = timestamps[0]["time"] if timestamps else datetime.strptime("2025-01-01 00:00:00", "%Y-%m-%d %H:%M:%S")

    # --- Преобразуем в секунды ---
    for t in timestamps:
        delta = t["time"] - start_time
        t["seconds"] = delta.total_seconds()

    # --- Присваиваем спикеров фразам ---
    for phrase in phrases:
        spks = [t["speaker"] for t in timestamps if t["speaker"] and phrase["start"] <= t["seconds"] <= phrase["end"]]
        phrase["speaker"] = spks[0] if spks else "Unknown"

    # --- Записываем результат ---
    with open(output_file, "w", encoding="utf-8") as f:
        for phrase in phrases:
            f.write(f"[{phrase['start']:.2f}s .. {phrase['end']:.2f}s] ({phrase['speaker']}) {phrase['text']}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python transcribe.py <audio_file>")
        sys.exit(1)
    audiofile = sys.argv[1]

    textfile = transcribe(audiofile)
    logfile = textfile.replace(".txt", ".log")

    merge_phrases_with_speakers(textfile, logfile, f"{textfile}".replace(".txt", ".merged.txt"))
