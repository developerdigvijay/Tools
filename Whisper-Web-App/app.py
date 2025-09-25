from flask import Flask, render_template, request, send_file
import whisper
import os
from werkzeug.utils import secure_filename
import datetime

# Add ffmpeg to PATH
os.environ["PATH"] += os.pathsep + r"d:\TOOLS\ffmpeg\bin"

app = Flask(__name__)

# Configure upload settings
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'output'
ALLOWED_EXTENSIONS = {'mp3', 'wav', 'ogg', 'm4a'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def ensure_folders_exist():
    for folder in [UPLOAD_FOLDER, OUTPUT_FOLDER]:
        if not os.path.exists(folder):
            os.makedirs(folder)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/transcribe', methods=['POST'])
def transcribe_audio():
    if 'file' not in request.files:
        return {'error': 'No file provided'}, 400
    
    file = request.files['file']
    if file.filename == '':
        return {'error': 'No file selected'}, 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Load Whisper model
        model = whisper.load_model("base")
        
        # Transcribe audio
        result = model.transcribe(filepath)
        
        # Generate output filename
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"transcript_{timestamp}.txt"
        output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)
        
        # Save transcription
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(result["text"])
        
        return {
            'success': True,
            'transcript': result["text"],
            'filename': output_filename
        }
    
    return {'error': 'Invalid file type'}, 400

if __name__ == '__main__':
    ensure_folders_exist()
    app.run(debug=True)