"""
Universal Video Downloader    script_dir = os.path.dirname(os.path.abspath(__file__))  # Get the directory where the script is located
    
    ydl_opts = {
        'format': 'bestvideo+bestaudio/best',
        'merge_output_format': 'mp4',
        'outtmpl': os.path.join(script_dir, '%(title)s [%(height)sp].%(ext)s'),
        'quiet': False,
        'noplaylist': True,
        'progress_hooks': [hook],
        'nocheckcertificate': True,
        'concurrent_fragment_downloads': 1,
        'ignoreerrors': True,
        'no_warnings': True,
        'extractor_args': {'youtube': {
            'player_client': ['android'],
            'player_skip': ['webpage', 'config']
        }}t (Command-Line)
------------------------------------------------
- Works with YouTube, Vimeo, Facebook, Instagram, Twitter, and more.
- Prompts the user for a video URL.
- Tries to download in 1080p if available, else best quality.
- Automatically cleans filenames to avoid OS file errors.
- Saves file in the current directory.
"""

import sys
import os
import re
import yt_dlp

def sanitize_filename(filename):
    """
    Remove invalid characters from filenames for all operating systems.
    """
    return re.sub(r'[\\/*?:"<>|]', '', filename)  # Remove invalid Windows/macOS chars

def download_video(video_url):
    """
    Download video from any supported website by programmatically finding the best quality.
    """
    # Define hook function first
    def hook(d):
        if d['status'] == 'finished':
            # The title from info_dict in the hook can be unreliable here, so we use a general message.
            print(f"\n✅ Done downloading and merging.")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    try:
        # 1. Extract all available format information without downloading
        print("\n🔄 Fetching video info to determine best quality...")
        with yt_dlp.YoutubeDL({'noplaylist': True, 'quiet': True}) as ydl:
            info_dict = ydl.extract_info(video_url, download=False)
            
        formats = info_dict.get('formats', [])
        
        # 2. Find the best video and best audio streams
        best_video = max(
            (f for f in formats if f.get('vcodec') != 'none' and f.get('acodec') == 'none'),
            key=lambda f: f.get('height', 0) * 1000 + f.get('fps', 0) + (f.get('vbr') or 0),
            default=None
        )
        
        best_audio = max(
            (f for f in formats if f.get('acodec') != 'none' and f.get('vcodec') == 'none'),
            key=lambda f: f.get('abr', 0),
            default=None
        )

        # Fallback if no separate streams are found
        if not best_video or not best_audio:
            best_format_id = 'bestvideo+bestaudio/best'
            print("Could not find separate streams, falling back to 'best' format.")
        else:
            best_format_id = f"{best_video['format_id']}+{best_audio['format_id']}"
            print(f"✅ Best quality found: {best_video.get('height')}p video + {best_audio.get('abr')}k audio. Starting download...")

        # 3. Set up downloader to use the exact best format ID
        ydl_opts = {
            'format': best_format_id,
            'merge_output_format': 'mp4',
            'outtmpl': os.path.join(script_dir, f"{sanitize_filename(info_dict['title'])} [%(height)sp].%(ext)s"),
            'quiet': False,
            'noplaylist': True,
            'progress_hooks': [hook],
            'nocheckcertificate': True,
            'ignoreerrors': True,
        }

        # 4. Download the selected format
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])

    except yt_dlp.utils.DownloadError as e:
        print(f"\n❌ Download error: {e}")

    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")

if __name__ == "__main__":
    video_url = input("Enter the video URL: ").strip()

    if not video_url:
        print("❌ No URL provided. Exiting...")
        sys.exit(1)

    download_video(video_url)