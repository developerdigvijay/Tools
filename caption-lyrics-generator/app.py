import warnings
warnings.filterwarnings("ignore")

from flask import Flask, render_template, request, send_from_directory
import os
import whisper
import srt
from datetime import timedelta
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate
from werkzeug.utils import secure_filename
import torch
import logging
from tqdm import tqdm

# Set up automatic device selection
device = "cuda" if torch.cuda.is_available() else "cpu"
if device == "cuda":
    torch.cuda.set_device(0)
    print(f"Using GPU: {torch.cuda.get_device_name(0)}")
else:
    print("Using CPU for processing")

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

UPLOAD_FOLDER = "uploads"
OUTPUT_FOLDER = "output"
ALLOWED_EXTENSIONS = {'mp3', 'wav', 'm4a'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["OUTPUT_FOLDER"] = OUTPUT_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32MB max file size

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def transcribe_audio(audio_path):
    """Transcribes audio using Whisper with automatic device selection."""
    try:
        print("\n=== Starting Transcription ===")
        
        # Load model based on available VRAM
        if device == "cuda" and torch.cuda.get_device_properties(0).total_memory > 6 * 1024 * 1024 * 1024:
            model_size = "large"
        else:
            model_size = "medium"
        
        print(f"Loading {model_size} model...")
        model = whisper.load_model(model_size).to(device)
        
        print("Transcribing audio...")
        result = model.transcribe(
            audio_path,
            temperature=0.0,
            fp16=(device == "cuda"),
            condition_on_previous_text=True,
            initial_prompt="This is a song with lyrics."
        )
        
        print("Processing segments...")
        subtitles = []
        for i, segment in enumerate(result["segments"]):
            start = timedelta(seconds=segment["start"])
            end = timedelta(seconds=segment["end"])
            text = segment["text"].strip()
            subtitles.append(srt.Subtitle(index=i+1, start=start, end=end, content=text))
        
        if device == "cuda":
            torch.cuda.empty_cache()
        
        return subtitles, result["text"]
    except Exception as e:
        print(f"Error during transcription: {str(e)}")
        raise

def generate_srt(subtitles, output_path, script=None, to_hinglish=False):
    """Generates SRT files with optional transliteration."""
    try:
        if script:
            transliterated_subtitles = []
            for sub in subtitles:
                if to_hinglish:
                    # Convert to Hindi first, then to ITRANS (Roman)
                    hindi_text = transliterate(sub.content, sanscript.ITRANS, sanscript.DEVANAGARI)
                    text = transliterate(hindi_text, sanscript.DEVANAGARI, sanscript.ITRANS)
                else:
                    text = transliterate(sub.content, sanscript.ITRANS, script)
                transliterated_subtitles.append(
                    srt.Subtitle(index=sub.index, start=sub.start, end=sub.end, content=text)
                )
            subtitles = transliterated_subtitles
            
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(srt.compose(subtitles))
            
    except Exception as e:
        print(f"Error generating SRT: {str(e)}")
        raise

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        if "file" not in request.files:
            return render_template("index.html", message="No file uploaded!")

        file = request.files["file"]
        if file.filename == "" or not allowed_file(file.filename):
            return render_template("index.html", message="Invalid file format! Upload MP3/WAV/M4A.")

        try:
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(filepath)
            
            # Transcribe audio
            subtitles, _ = transcribe_audio(filepath)
            
            # Generate English SRT
            eng_srt_file = os.path.join(app.config["OUTPUT_FOLDER"], f"{filename}_eng.srt")
            generate_srt(subtitles, eng_srt_file)
            
            # Generate Hindi SRT
            hindi_srt_file = os.path.join(app.config["OUTPUT_FOLDER"], f"{filename}_hindi.srt")
            generate_srt(subtitles, hindi_srt_file, sanscript.DEVANAGARI)
            
            # Generate Hinglish SRT
            hinglish_srt_file = os.path.join(app.config["OUTPUT_FOLDER"], f"{filename}_hinglish.srt")
            generate_srt(subtitles, hinglish_srt_file, None, to_hinglish=True)
            
            return render_template(
                "index.html",
                message="Transcription Completed!",
                eng_srt=f"{filename}_eng.srt",
                hindi_srt=f"{filename}_hindi.srt",
                hinglish_srt=f"{filename}_hinglish.srt"
            )

        except Exception as e:
            return render_template("index.html", message=f"Error: {str(e)}")

    return render_template("index.html")

@app.route("/download/<filename>")
def download_file(filename):
    response = send_from_directory(app.config["OUTPUT_FOLDER"], filename)
    response.headers["Content-Type"] = "application/x-subrip"
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response

if __name__ == "__main__":
    app.run(debug=True)
