from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
import yt_dlp as youtube_dl

class VideoDownloaderApp(App):
    def build(self):
        self.layout = BoxLayout(orientation='vertical')

        self.url_input = TextInput(hint_text="Enter the YouTube URL")
        self.layout.add_widget(self.url_input)

        self.quality_input = TextInput(hint_text="Choose quality (low/medium/high)")
        self.layout.add_widget(self.quality_input)

        self.download_button = Button(text="Download Video")
        self.download_button.bind(on_press=self.download_video)
        self.layout.add_widget(self.download_button)

        self.status_label = Label(text="")
        self.layout.add_widget(self.status_label)

        return self.layout

    def download_video(self, instance):
        url = self.url_input.text
        quality = self.quality_input.text.lower()

        try:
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
                self.status_label.text = "Invalid quality option."
                return

            with youtube_dl.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
                self.status_label.text = "Download completed!"

        except Exception as e:
            self.status_label.text = f"An error occurred: {e}"

if __name__ == "__main__":
    VideoDownloaderApp().run()
