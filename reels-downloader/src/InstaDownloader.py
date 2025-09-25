import instaloader
import os
from pathlib import Path
import re
from datetime import datetime
import time
import random

class InstaDownloader:
    def __init__(self):
        self.L = instaloader.Instaloader(
            download_videos=True,
            download_video_thumbnails=False,
            download_geotags=False,
            download_comments=False,
            save_metadata=False,
            compress_json=False,
            post_metadata_txt_pattern='',
            max_connection_attempts=3,
            request_timeout=30,
            sleep=True,
            quiet=False
        )
        
        self.L.context._session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': '*/*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Referer': 'https://www.instagram.com/',
        })
        
        self.session_file = "instagram_session.txt"

    def login(self):
        try:
            username = input("Enter Instagram username: ").strip()
            if not username:
                print("❌ Username cannot be empty.")
                return False

            self.session_file = f"instagram_session_{username}.txt"

            if os.path.exists(self.session_file):
                try:
                    self.L.load_session_from_file(username, self.session_file)
                    print(f"✓ Welcome back, {username}! Using saved session.")
                    return True
                except Exception as e:
                    print(f"⚠️  Could not load session: {e}. Please log in again.")
            
            print("\n⚠️  Login required for high-quality downloads")
            password = input("Enter Instagram password: ")
            
            time.sleep(random.uniform(2, 4))
            
            self.L.context.login(username, password)
            
            self.L.save_session_to_file(self.session_file)
            print("✓ Login successful")
            
            time.sleep(random.uniform(1, 2))
            return True
            
        except Exception as e:
            print(f"❌ Login failed: {str(e)}")
            if os.path.exists(self.session_file):
                os.remove(self.session_file)
            return False

    def extract_shortcode(self, url):
        patterns = [r"/(?:p|reel)/([^/]+)"]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1).split('?')[0]
        raise ValueError("❌ Invalid Instagram URL")

    def download_content(self, url):
        try:
            if not hasattr(self.L.context, 'username'):
                if not self.login():
                    return

            print("\n📥 Starting download...")
            
            time.sleep(random.uniform(2, 4))
            
            shortcode = self.extract_shortcode(url)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            download_path = Path(f"Instagram_Reels_Downloads/{timestamp}")
            download_path.mkdir(parents=True, exist_ok=True)
            
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    post = instaloader.Post.from_shortcode(self.L.context, shortcode)
                    print(f"⏳ Downloading: {post.title or 'Instagram Reel'}")
                    self.L.download_post(post, target=str(download_path))
                    break
                except instaloader.exceptions.InstaloaderException as e:
                    if attempt == max_retries - 1:
                        raise
                    print(f"Retry attempt {attempt + 1}/{max_retries}")
                    time.sleep(random.uniform(5, 10))
            
            for file in download_path.glob("*.txt"):
                file.unlink()
            
            print(f"✅ Download completed! Saved in: {download_path}")
            
            time.sleep(random.uniform(1, 2))
            
        except instaloader.exceptions.QueryReturnedNotFoundException:
            print("❌ Reel not found. Please check the URL.")
        except instaloader.exceptions.LoginRequiredException:
            print("❌ Login required. Please try logging in again.")
            if os.path.exists(self.session_file):
                os.remove(self.session_file)
            self.login()
        except instaloader.exceptions.InstaloaderException as e:
            print(f"❌ Download failed: {str(e)}")
            if "429" in str(e):
                print("⚠️  Rate limited. Please wait 5-10 minutes before trying again.")
                time.sleep(random.uniform(300, 600))
        except Exception as e:
            print(f"❌ Error: {str(e)}")

def main():
    print("📸 Instagram Reels Downloader")
    print("=" * 40)
    print("• Supports downloading Instagram Reels")
    print("• Downloads in highest quality")
    print("=" * 40)
    
    downloader = InstaDownloader()
    
    while True:
        try:
            url = input("\n📎 Paste Instagram Reels URL (or 'q' to quit): ").strip()
            if url.lower() == 'q':
                print("\n👋 Goodbye!")
                break
                
            downloader.download_content(url)
            print("\n" + "-" * 40)
            
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {str(e)}")

if __name__ == "__main__":
    main()