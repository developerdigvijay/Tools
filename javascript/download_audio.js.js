const ytdl = require("ytdl-core");
const fs = require("fs");
const path = require("path");
const readline = require("readline");

// Create an interface to read input from the console
const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
});

const downloadAudio = async (url, outputPath) => {
  try {
    console.log("Starting download...");

    // Download the audio stream from YouTube
    ytdl(url, { filter: "audioonly", quality: "highestaudio" })
      .pipe(fs.createWriteStream(outputPath))
      .on("finish", () => console.log("Download complete!"))
      .on("error", (error) => console.error("Error downloading audio:", error));
  } catch (error) {
    console.error("An error occurred:", error);
  }
};

rl.question("Enter the YouTube URL: ", (url) => {
  rl.question("Enter the output file name (e.g., audio.mp3): ", (fileName) => {
    const outputPath = path.resolve(__dirname, fileName);
    downloadAudio(url, outputPath);
    rl.close();
  });
});
