import instaloader
import os


def download_instagram_reel(reel_url, username, password, output_dir="downloads"):
    """
    Download an Instagram reel in the highest quality using Instaloader.

    Args:
        reel_url (str): The URL of the Instagram reel to download.
        username (str): Instagram username for login.
        password (str): Instagram password for login.
        output_dir (str): The directory where the reel will be saved. Defaults to "downloads".
    """
    try:
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)

        # Initialize Instaloader
        loader = instaloader.Instaloader(save_metadata=False, download_comments=False, post_metadata_txt_pattern="")

        # Log in to Instagram
        print("Logging in to Instagram...")
        loader.login(username, password)
        print("Login successful!")

        # Extract shortcode from URL
        if "instagram.com" in reel_url:
            shortcode = reel_url.split("/")[-2]
        else:
            raise ValueError("Invalid Instagram URL format.")

        # Download the reel
        print(f"Downloading reel from: {reel_url}")
        loader.download_post(instaloader.Post.from_shortcode(loader.context, shortcode), target=output_dir)
        print(f"Download complete. Reel saved in '{output_dir}' directory.")

    except instaloader.exceptions.LoginRequiredException:
        print("Login failed. Please check your username and password.")
    except instaloader.exceptions.InstaloaderException as e:
        print(f"An error occurred while downloading the reel: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")


if __name__ == "__main__":
    print("Instagram Reel Downloader")
    print("--------------------------")
    reel_url = input("Enter the Instagram reel URL: ").strip()
    username = input("Enter your Instagram username: ").strip()
    password = input("Enter your Instagram password: ").strip()

    try:
        download_instagram_reel(reel_url, username, password)
    except Exception as e:
        print(f"Failed to download reel: {e}")
