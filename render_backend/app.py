import asyncio
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from deep_translator import GoogleTranslator
import edge_tts
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

BASE_DIR = Path(__file__).resolve().parent
WORK_DIR = BASE_DIR / "jobs"
WORK_DIR.mkdir(exist_ok=True)

ALLOWED_VOICES = {
    "km-KH-SreymomNeural",
    "km-KH-PisethNeural",
    "en-US-AndrewNeural",
    "en-US-JennyNeural",
    "th-TH-PremwadeeNeural",
    "zh-CN-XiaoxiaoNeural",
    "ja-JP-NanamiNeural",
    "ko-KR-SunHiNeural",
}


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


async def synthesize_edge_tts(text: str, voice: str, rate_str: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate_str)
    await communicate.save(str(out_path))


def float_rate_to_edge(rate_float: float) -> str:
    pct = int(round((rate_float - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def translate_text(text: str, source: str, target: str) -> str:
    if not text.strip() or source == target:
        return text
    src = "auto" if source == "auto" else source
    return GoogleTranslator(source=src, target=target).translate(text)


def transcribe_audio_segments(audio_path: Path, source_lang: str):
    try:
        from faster_whisper import WhisperModel

        model_size = os.environ.get("WHISPER_MODEL", "tiny")
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        lang_arg = None if source_lang == "auto" else source_lang
        segments_iter, info = model.transcribe(str(audio_path), language=lang_arg, vad_filter=True)
        results = []
        for i, seg in enumerate(segments_iter, start=1):
            results.append(
                {
                    "id": f"seg-{i}",
                    "start": round(float(seg.start), 2),
                    "end": round(float(seg.end), 2),
                    "speaker": "Speaker 1",
                    "orig": seg.text.strip(),
                    "trans": "",
                }
            )
        detected = getattr(info, "language", source_lang)
        return results, detected
    except Exception:
        return [
            {
                "id": "seg-1",
                "start": 0.0,
                "end": 6.0,
                "speaker": "Speaker 1",
                "orig": "Edit or paste your text here to translate and dub with Piseth/Sreymom.",
                "trans": "",
            }
        ], (source_lang if source_lang != "auto" else "en")


@app.get("/")
def root():
    return jsonify({"service": "SomlengDub AI Backend", "status": "running", "ffmpeg": has_ffmpeg()})


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "ffmpeg": has_ffmpeg(), "voices": sorted(ALLOWED_VOICES)})


@app.post("/api/translate")
def api_translate():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    source = data.get("source", "auto")
    target = data.get("target", "km")
    if not text:
        return jsonify({"error": "Empty text"}), 400
    try:
        translated = translate_text(text, source, target)
        return jsonify({"translated": translated})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/tts", methods=["GET", "POST"])
def api_tts():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        text = (data.get("text") or "").strip()
        voice = data.get("voice", "km-KH-SreymomNeural")
        rate_val = float(data.get("rate", 1.0))
    else:
        text = (request.args.get("text") or "").strip()
        voice = request.args.get("voice", "km-KH-SreymomNeural")
        rate_val = float(request.args.get("rate", 1.0))

    if not text:
        return jsonify({"error": "Missing text"}), 400
    if voice not in ALLOWED_VOICES:
        voice = "km-KH-SreymomNeural"

    out_file = WORK_DIR / f"tts_{uuid.uuid4().hex}.mp3"
    try:
        asyncio.run(synthesize_edge_tts(text, voice, float_rate_to_edge(rate_val), out_file))
        return send_file(out_file, mimetype="audio/mpeg", as_attachment=False, download_name="voice.mp3")
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.post("/api/transcribe")
def api_transcribe():
    if "video" not in request.files:
        return jsonify({"error": "No video/audio file uploaded"}), 400
    f = request.files["video"]
    source_lang = request.form.get("sourceLang", "auto")
    target_lang = request.form.get("targetLang", "km")

    job_id = uuid.uuid4().hex[:12]
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    input_path = job_dir / (f.filename or "input.mp4")
    f.save(input_path)

    audio_wav = job_dir / "extracted.wav"
    if has_ffmpeg():
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(input_path), "-vn", "-ac", "1", "-ar", "16000", str(audio_wav)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )

    target_audio = audio_wav if audio_wav.exists() else input_path
    segments, detected_lang = transcribe_audio_segments(target_audio, source_lang)

    for seg in segments:
        try:
            seg["trans"] = translate_text(seg["orig"], detected_lang, target_lang)
        except Exception:
            seg["trans"] = seg["orig"]

    return jsonify({"jobId": job_id, "detectedLang": detected_lang, "segments": segments})


@app.post("/api/dub-video")
def api_dub_video():
    if not has_ffmpeg():
        return jsonify({"error": "ffmpeg is not installed on the server"}), 500

    job_id = request.form.get("jobId") or uuid.uuid4().hex[:12]
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    video_path = None
    if "video" in request.files and request.files["video"].filename:
        up = request.files["video"]
        video_path = job_dir / up.filename
        up.save(video_path)
    else:
        for candidate in job_dir.iterdir():
            if candidate.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
                video_path = candidate
                break

    if not video_path or not video_path.exists():
        return jsonify({"error": "Source video not found. Upload a video file first."}), 400

    segments = json.loads(request.form.get("segments", "[]"))
    voice = request.form.get("voice", "km-KH-SreymomNeural")
    if voice not in ALLOWED_VOICES:
        voice = "km-KH-SreymomNeural"
    rate_val = float(request.form.get("rate", 1.0))
    bgm_vol = float(request.form.get("bgmVolume", 0.2))
    dub_vol = float(request.form.get("dubVolume", 1.0))

    if not segments:
        return jsonify({"error": "No transcript segments provided"}), 400

    tts_files = []
    for idx, seg in enumerate(segments):
        text = (seg.get("trans") or seg.get("orig") or "").strip()
        if not text:
            continue
        seg_mp3 = job_dir / f"seg_{idx}.mp3"
        asyncio.run(synthesize_edge_tts(text, voice, float_rate_to_edge(rate_val), seg_mp3))
        delay_ms = max(0, int(float(seg.get("start", 0)) * 1000))
        tts_files.append((seg_mp3, delay_ms))

    if not tts_files:
        return jsonify({"error": "No valid text to synthesize"}), 400

    output_mp4 = job_dir / f"dubbed_{job_id}.mp4"
    cmd = ["ffmpeg", "-y", "-i", str(video_path)]
    for mp3_path, _ in tts_files:
        cmd.extend(["-i", str(mp3_path)])

    filter_parts = [f"[0:a]volume={bgm_vol}[bgm]"]
    mix_inputs = ["[bgm]"]
    for i, (_, delay_ms) in enumerate(tts_files, start=1):
        filter_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms},volume={dub_vol}[d{i}]")
        mix_inputs.append(f"[d{i}]")

    filter_parts.append("".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:duration=first:normalize=0[aout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_mp4),
        ]
    )

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0 or not output_mp4.exists():
        return jsonify({"error": "FFmpeg failed: " + proc.stderr.decode(errors="ignore")[-400:]}), 500

    return jsonify({"ok": True, "downloadUrl": f"/api/download/{job_id}"})


@app.get("/api/download/<job_id>")
def api_download(job_id: str):
    safe_id = "".join(c for c in job_id if c.isalnum())
    out_file = WORK_DIR / safe_id / f"dubbed_{safe_id}.mp4"
    if not out_file.exists():
        return jsonify({"error": "File not found"}), 404
    return send_file(out_file, mimetype="video/mp4", as_attachment=True, download_name=f"somlengdub_{safe_id}.mp4")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
