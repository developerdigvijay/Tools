import yt_dlp
import os
from pathlib import Path

def download_audio(url):
    try:
        # Configure yt-dlp options for best available audio
        ydl_opts = {
            # Format selection: Extract best audio only
            'format': 'ba',  # ba = best audio
            'extract_audio': True,
            'audio_format': 'mp3',
            'audio_quality': '0',  # 0 is the best quality
            
            # Output template
            'outtmpl': '%(title)s.%(ext)s',
            
            # Basic options
            'no_warnings': True,
            'quiet': False,
            
            # Progress display
            'progress_hooks': [progress_hook],
            
            # Network settings
            'socket_timeout': 30,
            'retries': 5,
            
            # User agent
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            }
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            print("\n📥 Fetching audio information...")
            info = ydl.extract_info(url, download=False)
            print(f"\n⏳ Downloading: {info.get('title', 'Audio')}")
            ydl.download([url])
            print("\n✅ Download completed!")

    except Exception as e:
        print(f"\n❌ An error occurred: {str(e)}")
        print("\n⚠️ Try these solutions:")
        print("1. Check if the video is available in your region")
        print("2. Try again in a few minutes")
        print("3. Make sure the URL is correct")

def progress_hook(d):
    if d['status'] == 'downloading':
        percent = d.get('_percent_str', '0%')
        speed = d.get('_speed_str', 'N/A')
        print(f"⏳ Downloading: {percent} at {speed}", end='\r')

if __name__ == "__main__":
    print("🎵 YouTube Audio Downloader (Best Available Quality)")
    print("=" * 45)
    
    while True:
        url = input("\n📎 Enter YouTube URL (or 'q' to quit): ").strip()
        if url.lower() == 'q':
            print("\n👋 Goodbye!")
            break
        
        download_audio(url)
        print("\n" + "-" * 45)