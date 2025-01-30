import os
import yt_dlp as youtube_dl

def download_video(url, quality):
    try:
        # Set options for downloading video based on the chosen quality
        if quality == 'low':
            ydl_opts = {
                'format': 'bestvideo[height<=360]+bestaudio/best',  # 360p or lower
                'outtmpl': '%(title)s.%(ext)s',
            }
        elif quality == 'medium':
            ydl_opts = {
                'format': 'bestvideo[height<=720]+bestaudio/best',  # Up to 720p
                'outtmpl': '%(title)s.%(ext)s',
            }
        elif quality == 'high':
            ydl_opts = {
                'format': 'bestvideo[height>720]+bestaudio/best',  # Higher than 720p
                'outtmpl': '%(title)s.%(ext)s',
            }
        else:
            print("Invalid quality option selected.")
            return

        with youtube_dl.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    url = input("Enter the YouTube URL: ")
    quality = input("Choose quality (low/medium/high): ").lower()
    download_video(url, quality)
