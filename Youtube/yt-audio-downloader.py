import os
import sys
import re
import subprocess

def check_dependencies():
    try:
        import yt_dlp
    except ImportError:
        print("Installing yt-dlp...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"])
        import yt_dlp
    
    # Check for FFmpeg in multiple possible locations
    possible_ffmpeg_paths = [
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'ffmpeg', 'bin', 'ffmpeg.exe'),  # From Tools directory
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ffmpeg', 'bin', 'ffmpeg.exe'),  # From Youtube directory
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'ffmpeg', 'bin', 'ffmpeg.exe')  # From root
    ]
    
    for ffmpeg_path in possible_ffmpeg_paths:
        if os.path.exists(ffmpeg_path):
            print(f"Found FFmpeg at: {ffmpeg_path}")
            return ffmpeg_path
            
    print("Error: FFmpeg not found. Looking in the following locations:")
    for path in possible_ffmpeg_paths:
        print(f"- {path}")
    print("\nPlease ensure FFmpeg is installed in one of these locations.")
    input("Press Enter to exit...")
    sys.exit(1)

# Check and update dependencies
ffmpeg_path = check_dependencies()
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

def is_valid_youtube_url(url):
    youtube_regex = r'^(https?://)?(www\.)?(youtube\.com|youtu\.be)/.+$'
    return bool(re.match(youtube_regex, url))

# Prompt the user for the YouTube URL
while True:
    url = input("Enter the YouTube video URL: ").strip()
    if is_valid_youtube_url(url):
        break
    print("Invalid YouTube URL. Please try again.")

# Use the current script directory as the output directory
dir_path = os.path.dirname(os.path.abspath(__file__))

# Ensure the output directory exists (should always exist)
os.makedirs(dir_path, exist_ok=True)

# Create output directory for audio files
output_dir = os.path.join(dir_path, 'output')
os.makedirs(output_dir, exist_ok=True)

print("Using output directory:", output_dir)

# yt-dlp options to download the best audio only
ydl_opts = {
    'format': 'bestaudio/best',  # Get best available audio
    'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),  # Save in output directory
    'noplaylist': True,  # Only download single video
    'quiet': False,  # Show download progress
    'ffmpeg_location': os.path.dirname(ffmpeg_path),  # Set FFmpeg location
    'postprocessors': [{
        'key': 'FFmpegExtractAudio',
        'preferredcodec': 'mp3',
        'preferredquality': '192',
    }],
    'verbose': True,  # Show detailed messages for debugging
    'no_warnings': False,  # Show warnings
    'ignoreerrors': False,  # Don't ignore errors
    'geo_bypass': True,  # Try to bypass geo-restrictions
}

try:
    # Download the audio using yt-dlp
    with YoutubeDL(ydl_opts) as ydl:
        print("Downloading highest quality audio...")
        ydl.download([url])
    print("Download completed successfully.")
except DownloadError as e:
    print(f"Error: Unable to download video. Details: {e}")
except Exception as e:
    print(f"An unexpected error occurred: {e}")

# Wait for user input before closing
input("\nPress Enter to exit...")
