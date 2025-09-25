import os
import yt_dlp as youtube_dl

def download_audio(url, quality):
    try:
        # Set options for downloading only audio based on the chosen quality
        if quality == 'low':
            ydl_opts = {
                'format': 'worstaudio/worst',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '64',  # Lower quality (64 kbps)
                }],
                'outtmpl': '%(title)s.%(ext)s',
            }
        elif quality == 'high':
            ydl_opts = {
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',  # Higher quality (192 kbps)
                }],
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
    quality = input("Choose quality (low/high): ").lower()
    download_audio(url, quality)
