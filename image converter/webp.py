from PIL import Image
import os

input_folder = 'PYTHON\image converter\originals'  # Folder where your original images are stored
output_folder = 'PYTHON\image converter\converted'  # Folder to store the converted images

# Ensure the output folder exists
if not os.path.exists(output_folder):
    os.makedirs(output_folder)

def convert_images_to_webp(input_folder, output_folder):
    # Loop through all files in the input folder
    for filename in os.listdir(input_folder):
        if filename.endswith((".jpg", ".jpeg", ".png")):  # Specify the image formats you want to convert
            img_path = os.path.join(input_folder, filename)
            
            # Open the image
            with Image.open(img_path) as img:
                # Get the filename without the extension
                name = os.path.splitext(filename)[0]
                
                # Convert and save the image in WebP format
                output_path = os.path.join(output_folder, f"{name}.webp")
                img.save(output_path, 'webp')
                print(f"Converted: {filename} -> {name}.webp")

if __name__ == "__main__":
    convert_images_to_webp(input_folder, output_folder)
