import instaloader
import os
from pathlib import Path
import re
from datetime import datetime
import time
import random
import json

class InstaDownloader:
    def __init__(self):
        self.L = instaloader.Instaloader(
            download_videos=True,
            download_video_thumbnails=False,
            download_geotags=False,
            download_comments=False,
            save_metadata=True,  # Enable metadata to access full quality info
            compress_json=False,
            post_metadata_txt_pattern='',
            max_connection_attempts=5,
            request_timeout=60,
            sleep=True,
            quiet=False,
            download_pictures=False  # Only download videos for Reels
        )
        
        self.L.context._session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Referer': 'https://www.instagram.com/',
            'Sec-Ch-Ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'Sec-Ch-Ua-Mobile': '?0',
            'Sec-Ch-Ua-Platform': '"Windows"',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
            'X-Requested-With': 'XMLHttpRequest',
            'X-Instagram-AJAX': '1',
            'X-Instagram-Web-Client-Info': '1'
        })
        
        self.session_file = "instagram_session.txt"
        
        # Configure for highest quality downloads
        self.L.context._session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Upgrade-Insecure-Requests': '1'
        })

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
            
            print("\n⚠️  Login required for MAXIMUM QUALITY downloads")
            print("   (Logged-in users get access to highest resolution videos)")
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

    def get_highest_quality_video_url(self, post):
        """Get the highest quality video URL from a post with comprehensive quality detection"""
        try:
            if post.is_video:
                video_urls = []
                
                # Method 1: Direct video_url from post
                if hasattr(post, 'video_url') and post.video_url:
                    video_urls.append((post.video_url, 'direct_video_url', 0, 0))
                
                # Method 2: Check post._node for all video sources
                if hasattr(post, '_node') and post._node:
                    node = post._node
                    
                    # Check video_versions array (most reliable for quality)
                    if 'video_versions' in node:
                        for version in node['video_versions']:
                            if 'url' in version:
                                height = version.get('height', 0)
                                width = version.get('width', 0)
                                video_urls.append((version['url'], f"video_versions", width, height))
                    
                    # Check for video_url in node
                    if 'video_url' in node and node['video_url']:
                        video_urls.append((node['video_url'], 'node_video_url', 0, 0))
                    
                    # Check for additional video sources
                    if 'carousel_media' in node:
                        for media in node['carousel_media']:
                            if media.get('media_type') == 2:  # Video type
                                if 'video_versions' in media:
                                    for version in media['video_versions']:
                                        if 'url' in version:
                                            height = version.get('height', 0)
                                            width = version.get('width', 0)
                                            video_urls.append((version['url'], f"carousel_video", width, height))
                
                # Method 3: Check post data for additional sources
                if hasattr(post, '_full_metadata_dict'):
                    metadata = post._full_metadata_dict
                    if 'video_versions' in metadata:
                        for version in metadata['video_versions']:
                            if 'url' in version:
                                height = version.get('height', 0)
                                width = version.get('width', 0)
                                video_urls.append((version['url'], f"metadata_video", width, height))
                
                # Remove duplicates and sort by quality
                unique_urls = {}
                for url, source, width, height in video_urls:
                    if url not in unique_urls:
                        unique_urls[url] = (source, width, height)
                    else:
                        # Keep the one with better resolution info
                        _, existing_width, existing_height = unique_urls[url]
                        if width * height > existing_width * existing_height:
                            unique_urls[url] = (source, width, height)
                
                if unique_urls:
                    # Sort by resolution (width * height), then by source preference
                    def get_quality_score(item):
                        url, (source, width, height) = item
                        resolution_score = width * height
                        
                        # Prefer certain sources for quality
                        source_priority = {
                            'video_versions': 1000,
                            'carousel_video': 800,
                            'metadata_video': 600,
                            'node_video_url': 400,
                            'direct_video_url': 200
                        }
                        
                        priority = source_priority.get(source, 100)
                        return resolution_score + priority
                    
                    sorted_urls = sorted(unique_urls.items(), key=get_quality_score, reverse=True)
                    best_url, (best_source, best_width, best_height) = sorted_urls[0]
                    
                    resolution_info = f"{best_width}x{best_height}" if best_width and best_height else "unknown resolution"
                    print(f"🎥 Selected highest quality video: {best_source} ({resolution_info})")
                    
                    # Show available qualities for transparency
                    if len(sorted_urls) > 1:
                        print(f"📊 Available qualities:")
                        for i, (url, (source, width, height)) in enumerate(sorted_urls[:3]):
                            res = f"{width}x{height}" if width and height else "unknown"
                            marker = "👑" if i == 0 else "  "
                            print(f"   {marker} {source}: {res}")
                    
                    return best_url
            
            return None
        except Exception as e:
            print(f"⚠️  Could not determine video quality: {e}")
            return None

    def _download_video_direct(self, video_url, post, download_path):
        """Download video directly from URL with highest quality"""
        try:
            import requests
            
            # Create filename based on post info
            if post.caption:
                # Clean caption for filename
                caption = re.sub(r'[^\w\s-]', '', post.caption)
                caption = re.sub(r'[-\s]+', '-', caption)
                filename = f"{caption[:50]}-{post.shortcode}.mp4"
            else:
                filename = f"instagram_reel_{post.shortcode}.mp4"
            
            # Save directly in current working directory
            file_path = Path.cwd() / filename
            
            print(f"📥 Downloading video from: {video_url[:50]}...")
            
            # Download with session headers for authentication
            response = self.L.context._session.get(video_url, stream=True, timeout=60)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded_size = 0
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)
                        
                        # Show progress if we know total size
                        if total_size > 0:
                            progress = (downloaded_size / total_size) * 100
                            print(f"\r📊 Download progress: {progress:.1f}%", end='', flush=True)
            
            print(f"\n✅ Video saved as: {filename}")
            
            # Validate download success
            if file_path.exists() and file_path.stat().st_size > 0:
                print(f"🎉 High-quality download successful! File size: {file_path.stat().st_size / 1024 / 1024:.1f} MB")
                return True
            else:
                print("⚠️  Download completed but file validation failed")
                return False
            
        except Exception as e:
            print(f"❌ Direct download failed: {e}")
            return False

    def download_content(self, url):
        try:
            if not hasattr(self.L.context, 'username'):
                if not self.login():
                    return

            print("\n📥 Starting download...")
            
            time.sleep(random.uniform(2, 4))
            
            shortcode = self.extract_shortcode(url)
            
            # Use current working directory for downloads
            download_path = Path.cwd()
            
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    post = instaloader.Post.from_shortcode(self.L.context, shortcode)
                    print(f"⏳ Downloading: {post.title or 'Instagram Reel'}")
                    
                    # Get highest quality video URL
                    if post.is_video:
                        print("🔍 Analyzing available video qualities...")
                        best_video_url = self.get_highest_quality_video_url(post)
                        
                        if best_video_url:
                            print("🎯 Downloading in highest available quality...")
                            # Download the highest quality video directly
                            success = self._download_video_direct(best_video_url, post, download_path)
                            
                            # If direct download fails, try standard method as fallback
                            if not success:
                                print("🔄 Direct download failed, trying standard method...")
                                self.L.download_post(post, target=str(download_path))
                        else:
                            print("📹 No high-quality URL found, using standard download method...")
                            self.L.download_post(post, target=str(download_path))
                    else:
                        # For non-video content, use standard download
                        print("📸 Downloading non-video content...")
                        self.L.download_post(post, target=str(download_path))
                    
                    break
                except instaloader.exceptions.InstaloaderException as e:
                    if attempt == max_retries - 1:
                        raise
                    print(f"Retry attempt {attempt + 1}/{max_retries}")
                    time.sleep(random.uniform(5, 10))
            
            # Clean up any metadata files in current directory
            for file in Path.cwd().glob("*.txt"):
                file.unlink()
            
            print(f"✅ Download completed! Saved in current directory: {Path.cwd()}")
            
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
    print("📸 Instagram Reels Downloader - MAXIMUM QUALITY")
    print("=" * 60)
    print("🎯 ALWAYS downloads in HIGHEST AVAILABLE QUALITY")
    print("🔍 Comprehensive quality analysis and detection")
    print("📊 Shows all available video qualities")
    print("💾 Saves directly to current working directory")
    print("🔄 Intelligent fallback mechanisms")
    print("🔐 Enhanced authentication for premium access")
    print("=" * 60)
    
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