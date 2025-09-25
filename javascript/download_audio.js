const ytdl = require("ytdl-core");
const fs = require("fs");
const path = require("path");
const readline = require("readline");
const cliProgress = require("cli-progress");

// Create an interface to read input from the console
const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
});

const downloadAudio = async (url, outputPath) => {
  try {
    console.log("Starting download...");

    const audioStream = ytdl(url, {
      filter: "audioonly",
      quality: "highestaudio",
    });

    const progressBar = new cliProgress.SingleBar(
      {},
      cliProgress.Presets.shades_classic
    );

    let totalSize = 0;
    audioStream.on('response', (res) => {
      totalSize = parseInt(res.headers['content-length'], 10);
      console.log(`Downloading...`);
      progressBar.start(totalSize, 0);
    });

    const fileStream = fs.createWriteStream(outputPath);

    let downloadedSize = 0;

    audioStream.on("data", (chunk) => {
      downloadedSize += chunk.length;
      progressBar.update(downloadedSize);
    });

    audioStream.pipe(fileStream);

    fileStream.on("finish", () => {
      progressBar.stop();
      console.log("\nDownload complete!");
      rl.close();
    });

    fileStream.on("error", (error) => {
      progressBar.stop();
      console.error("\nError writing to file:", error);
      rl.close();
    });

    audioStream.on("error", (error) => {
      progressBar.stop();
      console.error("\nError downloading audio:", error);
      rl.close();
    });
  } catch (error) {
    console.error("An error occurred:", error.message);
    rl.close();
  }
};

rl.question("Enter the YouTube URL: ", (url) => {
  rl.question("Enter the output file name (e.g., audio.mp3): ", (fileName) => {
    const outputDir = path.resolve(__dirname, "output");
    if (!fs.existsSync(outputDir)) {
      fs.mkdirSync(outputDir);
    }
    const outputPath = path.resolve(outputDir, fileName);
    downloadAudio(url, outputPath);
  });
});
