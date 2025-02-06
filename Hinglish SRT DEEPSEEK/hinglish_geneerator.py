# Requirements: pip install torch transformers whisper pandas pydub

import torch
import whisper
from transformers import pipeline
from pydub import AudioSegment
import pandas as pd
import os

class HinglishCaptionGenerator:
    def __init__(self):
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"Device set to use {self.device}")
        
        # Load Whisper model for Hindi audio transcription
        self.model = whisper.load_model("base").to(self.device).float()
        
        # Load translation model
        self.translator = pipeline(
            "translation",
            model="Helsinki-NLP/opus-mt-en-hi",
            device=0 if torch.cuda.is_available() else -1
        )

    def process_audio(self, audio_path):
        # Convert audio to wav format
        audio = AudioSegment.from_file(audio_path)
        audio.export("temp.wav", format="wav")
        
        # Transcribe Hindi audio directly
        result = self.model.transcribe(
            "temp.wav", 
            language="hi",  # Set language to Hindi
            fp16=False
        )
        
        os.remove("temp.wav")
        return result["segments"]

    def translate_to_hinglish(self, text):
        # First get Hindi translation
        translated = self.translator(text, max_length=400)[0]['translation_text']
        
        # Dictionary of Hindi to Hinglish conversions
        hindi_to_hinglish = {
            'है': 'hai',
            'हूँ': 'hoon',
            'और': 'aur',
            'में': 'mein',
            'क्या': 'kya',
            'नहीं': 'nahi',
            'मैं': 'main',
            'हैं': 'hain',
            'को': 'ko',
            'का': 'ka',
            'की': 'ki',
            'एक': 'ek',
            'जा': 'ja',
            'रहा': 'raha',
            'रही': 'rahi',
            'कर': 'kar',
            'हो': 'ho',
            'था': 'tha',
            'थी': 'thi',
            'कुछ': 'kuch',
            'तो': 'to',
            'ये': 'ye',
            'वो': 'wo',
            'लिए': 'liye',
            'साथ': 'saath',
            'अपना': 'apna',
            'उस': 'us',
            'इस': 'is',
            'पर': 'par',
            # Add more mappings as needed
        }
        
        # Replace Hindi words with Hinglish
        hinglish = translated
        for hindi, roman in hindi_to_hinglish.items():
            hinglish = hinglish.replace(hindi, roman)
        
        return hinglish

    def create_srt(self, segments, output_file):
        with open(output_file, 'w', encoding='utf-8') as f:
            for i, segment in enumerate(segments, 1):
                start = self.format_timestamp(segment['start'])
                end = self.format_timestamp(segment['end'])
                text = self.translate_to_hinglish(segment['text'])
                
                f.write(f"{i}\n")
                f.write(f"{start} --> {end}\n")
                f.write(f"{text.strip()}\n\n")

    def format_timestamp(self, seconds):
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = seconds % 60
        milliseconds = int((seconds % 1) * 1000)
        seconds = int(seconds)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

if __name__ == "__main__":
    generator = HinglishCaptionGenerator()
    input_audio = "input.mp3"  # Your Hindi audio file
    output_srt = "output.srt"
    
    segments = generator.process_audio(input_audio)
    generator.create_srt(segments, output_srt)
    print(f"SRT file generated: {output_srt}")