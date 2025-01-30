import os
import yt_dlp as youtube_dl

def download_video(url, resolution="1080p"):
    try:
        ydl_opts = {
            'format': f'bestvideo[height<={resolution[:-1]}]+bestaudio/best',
            'outtmpl': '%(title)s.%(ext)s',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'nocheckcertificate': True,
            'ignoreerrors': False,
            'quiet': False,
            'no_warnings': False,
            'progress_hooks': [progress_hook],
        }

        with youtube_dl.YoutubeDL(ydl_opts) as ydl:
            print("Fetching video information...")
            info = ydl.extract_info(url, download=False)
            print(f"\nDownloading: {info.get('title', 'Video')}")
            ydl.download([url])
            print("\nDownload completed!")

    except Exception as e:
        print(f"\nAn error occurred: {e}")

def progress_hook(d):
    if d['status'] == 'downloading':
        percent = d.get('_percent_str', '0%')
        speed = d.get('_speed_str', 'N/A')
        print(f"Downloading: {percent} at {speed}", end='\r')

if __name__ == "__main__":
    print("YouTube Video Downloader (Default: 1080p)")
    print("-" * 40)
    
    url = input("Enter YouTube URL: ")
    download_video(url)
