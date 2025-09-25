from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
import yt_dlp as youtube_dl
import threading

class VideoDownloaderApp(App):
    def build(self):
        self.layout = BoxLayout(orientation='vertical', padding=10, spacing=10)

        self.url_input = TextInput(hint_text="Enter the YouTube URL", size_hint_y=None, height=40)
        self.layout.add_widget(self.url_input)

        self.download_button = Button(text="Download Video", size_hint_y=None, height=40)
        self.download_button.bind(on_press=self.start_download_thread)
        self.layout.add_widget(self.download_button)

        self.status_label = Label(text="", size_hint_y=None, height=40)
        self.layout.add_widget(self.status_label)

        return self.layout

    def start_download_thread(self, instance):
        url = self.url_input.text
        if not url:
            self.status_label.text = "Please enter a URL."
            return

        # Visual feedback on click
        self.download_button.text = "Downloading..."
        self.download_button.disabled = True
        self.status_label.text = "Starting download..."

        # Run download in a separate thread to avoid freezing the UI
        thread = threading.Thread(target=self.download_video, args=(url,))
        thread.start()

    def download_video(self, url):
        ffmpeg_path = 'd:\\TOOLS\\ffmpeg\\bin'

        try:
            # Default to 1080p, fallback to best available
            ydl_opts = {
                'format': 'bestvideo[height<=1080]+bestaudio/best',
                'outtmpl': '%(title)s.%(ext)s',
                'ffmpeg_location': ffmpeg_path,
                'progress_hooks': [self.update_status],
            }

            with youtube_dl.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        
        except Exception as e:
            self.status_label.text = f"An error occurred: {e}"
        
        finally:
            # Restore button state
            self.download_button.text = "Download Video"
            self.download_button.disabled = False

    def update_status(self, d):
        if d['status'] == 'downloading':
            self.status_label.text = f"Downloading: {d['_percent_str']} of {d['_total_bytes_str']} at {d['_speed_str']}"
        elif d['status'] == 'finished':
            self.status_label.text = "Download completed! Merging files..."
        

if __name__ == "__main__":
    VideoDownloaderApp().run()
