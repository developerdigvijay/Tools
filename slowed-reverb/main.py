import os
from pydub import AudioSegment
import numpy as np
import soundfile as sf
from scipy.signal import convolve


def slow_audio(input_file, slowdown_factor=0.85):
    """
    Slows down audio by the given factor.
    """
    try:
        audio = AudioSegment.from_file(input_file)
    except Exception as e:
        raise FileNotFoundError(f"Error loading audio file: {e}")

    slowed_audio = audio._spawn(audio.raw_data, overrides={
        "frame_rate": int(audio.frame_rate * slowdown_factor)
    }).set_frame_rate(audio.frame_rate)
    return slowed_audio


def add_reverb(audio_array, sr, reverb_decay=0.5):
    """
    Applies a simple reverb effect using convolution.
    """
    impulse_duration = 0.5  # 500ms reverb tail
    impulse = np.exp(-np.linspace(0, impulse_duration, int(sr * impulse_duration)) / reverb_decay)
    reverbed_audio = convolve(audio_array, impulse, mode='same')
    return reverbed_audio


def process_audio(input_path, output_path, slowdown_factor=0.85, reverb_decay=0.5):
    """
    Processes audio to add slowed and reverb effects.
    """
    print(f"Processing file: {input_path}")

    # Step 1: Slow down the audio
    slowed_audio = slow_audio(input_path, slowdown_factor)

    # Step 2: Convert slowed audio to a numpy array
    samples = np.array(slowed_audio.get_array_of_samples(), dtype=np.float32)

    # Handle stereo/mono channels
    if slowed_audio.channels == 2:
        samples = samples.reshape((-1, 2))
        reverbed_audio = np.column_stack([
            add_reverb(samples[:, 0], slowed_audio.frame_rate, reverb_decay),
            add_reverb(samples[:, 1], slowed_audio.frame_rate, reverb_decay)
        ])
    else:
        reverbed_audio = add_reverb(samples, slowed_audio.frame_rate, reverb_decay)

    # Step 3: Normalize audio to prevent clipping
    reverbed_audio = reverbed_audio / np.max(np.abs(reverbed_audio))

    # Step 4: Save the output audio
    sf.write(output_path, reverbed_audio, slowed_audio.frame_rate)
    print(f"Slowed and reverbed audio saved at: {output_path}")


if __name__ == "__main__":
    # Input and output paths
    input_file = input("Enter the path to your input audio file (e.g., input/MySong.mp3): ").strip()
    output_file = "output/slowed_reverb_output.wav"

    # Ensure output directory exists
    os.makedirs("output", exist_ok=True)

    # Validate the input file
    if not os.path.isfile(input_file):
        print(f"Error: File '{input_file}' not found.")
        exit(1)

    try:
        # Process the audio
        process_audio(input_file, output_file)
    except Exception as e:
        print(f"An error occurred: {e}")
