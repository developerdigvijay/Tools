from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserIconView
from kivy.core.window import Window
import yt_dlp as youtube_dl
import os

class VideoDownloaderApp(App):
    def build(self):
        # Set a modern window size
        Window.size = (400, 600)
        Window.clearcolor = (0.15, 0.15, 0.15, 1)  # Dark grey background

        # Main layout with padding and spacing
        self.layout = BoxLayout(orientation='vertical', padding=20, spacing=20)

        # Adding a header image (you can replace 'header.png' with your image)
        header = Image(source='header.png', size_hint=(1, 0.3))
        self.layout.add_widget(header)

        # URL input field
        self.url_input = TextInput(
            hint_text="Enter the YouTube URL",
            multiline=False,
            size_hint=(1, 0.1),
            font_size=18,
            background_color=(0.25, 0.25, 0.25, 1),  # Slightly lighter grey
            foreground_color=(1, 1, 1, 1),
            cursor_color=(1, 0.75, 0, 1),  # Gold cursor
            padding_y=[10, 10]
        )
        self.layout.add_widget(self.url_input)

        # Quality input field
        self.quality_input = TextInput(
            hint_text="Choose quality (low/medium/high)",
            multiline=False,
            size_hint=(1, 0.1),
            font_size=18,
            background_color=(0.25, 0.25, 0.25, 1),
            foreground_color=(1, 1, 1, 1),
            cursor_color=(1, 0.75, 0, 1),
            padding_y=[10, 10]
        )
        self.layout.add_widget(self.quality_input)

        # Button to choose download directory
        self.select_dir_button = Button(
            text="Select Download Directory",
            size_hint=(1, 0.15),
            font_size=16,
            background_color=(0.35, 0.35, 0.35, 1),
            color=(1, 1, 1, 1)
        )
        self.select_dir_button.bind(on_press=self.open_file_chooser)
        self.layout.add_widget(self.select_dir_button)

        # Download button
        self.download_button = Button(
            text="Download Video",
            size_hint=(1, 0.15),
            font_size=20,
            background_color=(1, 0.75, 0, 1),  # Gold button
            color=(0, 0, 0, 1)  # Black text
        )
        self.download_button.bind(on_press=self.download_video)
        self.layout.add_widget(self.download_button)

        # Status label
        self.status_label = Label(
            text="",
            size_hint=(1, 0.2),
            font_size=16,
            color=(1, 1, 1, 1)  # White text
        )
        self.layout.add_widget(self.status_label)

        # Default download directory
        self.selected_dir = os.path.expanduser("~")  # Default to the user's home directory

        return self.layout

    def open_file_chooser(self, instance):
        filechooser = FileChooserIconView(path=self.selected_dir, dirselect=True)
        popup = Popup(title="Select Directory", content=filechooser, size_hint=(0.9, 0.9))

        def on_selection(instance, selection):
            if selection:
                self.selected_dir = selection[0]
                self.select_dir_button.text = f"Directory: {os.path.basename(self.selected_dir)}"  # Display folder name
            popup.dismiss()

        filechooser.bind(on_selection=on_selection)
        popup.open()

    def download_video(self, instance):
        url = self.url_input.text
        quality = self.quality_input.text.lower()

        try:
            if quality == 'low':
                ydl_opts = {
                    'format': 'bestvideo[height<=360]+bestaudio/best',  # 360p or lower
                    'outtmpl': os.path.join(self.selected_dir, '%(title)s.%(ext)s'),
                }
            elif quality == 'medium':
                ydl_opts = {
                    'format': 'bestvideo[height<=720]+bestaudio/best',  # Up to 720p
                    'outtmpl': os.path.join(self.selected_dir, '%(title)s.%(ext)s'),
                }
            elif quality == 'high':
                ydl_opts = {
                    'format': 'bestvideo[height>720]+bestaudio/best',  # Higher than 720p
                    'outtmpl': os.path.join(self.selected_dir, '%(title)s.%(ext)s'),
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
