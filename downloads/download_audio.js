"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const readline = require("readline");
const cliProgress = require("cli-progress");
const YTDlpWrap = require("yt-dlp-wrap").default;

function askQuestion(rl, question) {
  return new Promise((resolve, reject) => {
    const handleClose = () => reject(new Error("Input closed before an answer was provided."));
    rl.once("close", handleClose);
    rl.question(question, (answer) => {
      rl.removeListener("close", handleClose);
      resolve(answer);
    });
  });
}

function isExecutable(filePath) {
  try {
    fs.accessSync(filePath, process.platform === "win32" ? fs.constants.F_OK : fs.constants.X_OK);
    return fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
}

function findOnPath(binaryName) {
  const extensions = process.platform === "win32"
    ? (process.env.PATHEXT || ".EXE;.CMD;.BAT").split(";")
    : [""];
  const names = path.extname(binaryName)
    ? [binaryName]
    : extensions.map((extension) => `${binaryName}${extension}`);

  for (const directory of (process.env.PATH || "").split(path.delimiter).filter(Boolean)) {
    for (const name of names) {
      const candidate = path.join(directory, name);
      if (isExecutable(candidate)) {
        return path.resolve(candidate);
      }
    }
  }
  return null;
}

function commonFfmpegPaths() {
  const scriptDir = __dirname;
  if (process.platform === "win32") {
    const localAppData = process.env.LOCALAPPDATA || "";
    const programFiles = process.env.ProgramFiles || "C:\\Program Files";
    return [
      path.join(scriptDir, "ffmpeg.exe"),
      path.join(scriptDir, "ffmpeg", "bin", "ffmpeg.exe"),
      path.join(localAppData, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
      path.join(localAppData, "Microsoft", "WinGet", "Packages"),
      path.join(process.env.USERPROFILE || "", "scoop", "shims", "ffmpeg.exe"),
      path.join(process.env.ProgramData || "C:\\ProgramData", "chocolatey", "bin", "ffmpeg.exe"),
      "C:\\ffmpeg\\bin\\ffmpeg.exe",
      path.join(programFiles, "ffmpeg", "bin", "ffmpeg.exe"),
    ].filter((candidate) => candidate !== "");
  }

  const ffmpegName = "ffmpeg";
  const platformPaths = process.platform === "darwin"
    ? ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    : ["/usr/bin", "/usr/local/bin", "/snap/bin"];
  return [
    path.join(scriptDir, ffmpegName),
    path.join(scriptDir, "ffmpeg", "bin", ffmpegName),
    ...platformPaths.map((directory) => path.join(directory, ffmpegName)),
  ];
}

function findInDirectory(directory, fileName, maxDepth = 4) {
  if (!fs.existsSync(directory) || maxDepth < 0) {
    return null;
  }

  let entries;
  try {
    entries = fs.readdirSync(directory, { withFileTypes: true });
  } catch {
    return null;
  }

  for (const entry of entries) {
    const candidate = path.join(directory, entry.name);
    if (entry.isFile() && entry.name.toLowerCase() === fileName.toLowerCase()) {
      return candidate;
    }
    if (entry.isDirectory()) {
      const nested = findInDirectory(candidate, fileName, maxDepth - 1);
      if (nested) {
        return nested;
      }
    }
  }
  return null;
}

function findFfmpeg() {
  const fromPath = findOnPath("ffmpeg");
  if (fromPath) {
    return fromPath;
  }

  const executableName = process.platform === "win32" ? "ffmpeg.exe" : "ffmpeg";
  for (const candidate of commonFfmpegPaths()) {
    if (isExecutable(candidate)) {
      return path.resolve(candidate);
    }
    if (fs.existsSync(candidate) && fs.statSync(candidate).isDirectory()) {
      const found = findInDirectory(candidate, executableName);
      if (found && isExecutable(found)) {
        return path.resolve(found);
      }
    }
  }
  return null;
}

function ffmpegInstallInstructions() {
  if (process.platform === "win32") {
    return "Install FFmpeg with: winget install Gyan.FFmpeg";
  }
  if (process.platform === "darwin") {
    return "Install FFmpeg with: brew install ffmpeg";
  }
  return "Install FFmpeg with your package manager, for example: sudo apt install ffmpeg";
}

function youtubeDlpCachePath() {
  let cacheRoot;
  if (process.platform === "win32") {
    cacheRoot = process.env.LOCALAPPDATA || os.homedir();
  } else if (process.platform === "darwin") {
    cacheRoot = path.join(os.homedir(), "Library", "Caches");
  } else {
    cacheRoot = process.env.XDG_CACHE_HOME || path.join(os.homedir(), ".cache");
  }
  const binaryName = process.platform === "win32" ? "yt-dlp.exe" : "yt-dlp";
  return path.join(cacheRoot, "youtube-audio-downloader", binaryName);
}

async function ensureYtDlp() {
  const fromPath = findOnPath("yt-dlp");
  if (fromPath) {
    return fromPath;
  }

  const cachedBinary = youtubeDlpCachePath();
  if (isExecutable(cachedBinary)) {
    return cachedBinary;
  }

  console.log("yt-dlp was not found on PATH. Downloading the latest binary from GitHub...");
  fs.mkdirSync(path.dirname(cachedBinary), { recursive: true });
  await YTDlpWrap.downloadFromGithub(cachedBinary);
  if (!isExecutable(cachedBinary)) {
    throw new Error("yt-dlp download completed, but the binary could not be run.");
  }
  return cachedBinary;
}

function normalizeYoutubeUrl(value) {
  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }

  const normalized = /^[a-z][a-z\d+.-]*:\/\//i.test(trimmed)
    ? trimmed
    : `https://${trimmed}`;
  let parsed;
  try {
    parsed = new URL(normalized);
  } catch {
    return null;
  }

  const host = parsed.hostname.toLowerCase();
  const isYoutubeHost = host === "youtu.be"
    || host === "youtube.com"
    || host.endsWith(".youtube.com");
  if (!isYoutubeHost || !["http:", "https:"].includes(parsed.protocol)) {
    return null;
  }

  if (host === "youtu.be") {
    return parsed.pathname.split("/").filter(Boolean).length ? parsed.toString() : null;
  }
  if (parsed.pathname === "/watch") {
    return parsed.searchParams.has("v") || parsed.searchParams.has("list")
      ? parsed.toString()
      : null;
  }
  if (parsed.pathname === "/playlist") {
    return parsed.searchParams.has("list") ? parsed.toString() : null;
  }
  if (parsed.pathname.startsWith("/shorts/")) {
    return parsed.pathname.split("/").filter(Boolean).length >= 2 ? parsed.toString() : null;
  }
  return parsed.searchParams.has("list") ? parsed.toString() : null;
}

function safeMp3Name(value) {
  const baseName = path.basename(value.trim())
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
    .replace(/[. ]+$/g, "")
    .trim();
  const nameWithoutExtension = baseName.replace(/\.[^.]+$/, "");
  return `${nameWithoutExtension || "audio"}.mp3`;
}

function availableOutputPath(outputDir, requestedName) {
  const parsed = path.parse(requestedName);
  let candidate = path.join(outputDir, requestedName);
  let suffix = 1;
  while (fs.existsSync(candidate)) {
    candidate = path.join(outputDir, `${parsed.name} (${suffix})${parsed.ext}`);
    suffix += 1;
  }
  return candidate;
}

function readableDownloadError(error) {
  const message = String(error && error.message ? error.message : error).toLowerCase();
  if (message.includes("input closed")) {
    return "No input was received. Run the command again when ready.";
  }
  if (["private", "sign in", "login required"].some((part) => message.includes(part))) {
    return "This video is private or requires an account.";
  }
  if (["unavailable", "removed", "not available", "region"].some((part) => message.includes(part))) {
    return "This video is unavailable or restricted.";
  }
  if (["timed out", "connection", "network", "enotfound", "econnreset", "unable to download webpage"]
    .some((part) => message.includes(part))) {
    return "Network error. Check your internet connection and try again.";
  }
  if (["permission", "access is denied", "eacces", "eperm"].some((part) => message.includes(part))) {
    return "Permission denied while saving the audio file.";
  }
  if (message.includes("enoent") || message.includes("spawn")) {
    return "Could not start yt-dlp or FFmpeg. Check that the binaries are installed and accessible.";
  }
  return "The audio download failed. Check the URL and try again.";
}

function runYtDlp(wrap, args, progressBar) {
  return new Promise((resolve, reject) => {
    const process = wrap.exec(args);
    process.on("progress", (progress) => {
      const percent = Number.isFinite(progress.percent)
        ? Math.max(0, Math.min(100, progress.percent))
        : 0;
      progressBar.update(percent, {
        speed: progress.currentSpeed || "starting",
        eta: progress.eta || "--",
      });
    });
    process.once("error", reject);
    process.once("close", (code) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`yt-dlp exited with status ${code}`));
      }
    });
  });
}

async function downloadAudio(url, requestedName, binaryPath, ffmpegPath) {
  const outputDir = path.resolve(__dirname, "output");
  fs.mkdirSync(outputDir, { recursive: true });
  const outputPath = availableOutputPath(outputDir, safeMp3Name(requestedName));
  const progressBar = new cliProgress.SingleBar({
    format: " {bar} {percentage}% | {speed} | ETA {eta}s",
  }, cliProgress.Presets.shades_classic);
  progressBar.start(100, 0, { speed: "starting", eta: "--" });

  try {
    const wrap = new YTDlpWrap(binaryPath);
    const args = [
      "--format", "bestaudio/best",
      "--extract-audio",
      "--audio-format", "mp3",
      "--audio-quality", "0",
      "--ffmpeg-location", path.dirname(ffmpegPath),
      "--output", outputPath,
      "--no-playlist",
      "--newline",
      "--no-colors",
      url,
    ];
    await runYtDlp(wrap, args, progressBar);

    if (!fs.existsSync(outputPath) || fs.statSync(outputPath).size === 0) {
      throw new Error("The audio output file was not created or is empty.");
    }
    console.log(`\nSaved MP3: ${outputPath}`);
  } finally {
    progressBar.stop();
  }
}

async function promptForUrl(rl) {
  while (true) {
    const input = await askQuestion(rl, "Enter the YouTube video or playlist URL: ");
    const url = input ? normalizeYoutubeUrl(input) : null;
    if (url) {
      return url;
    }
    console.log("Please enter a valid YouTube video or playlist URL.");
  }
}

async function main() {
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  try {
    const url = await promptForUrl(rl);
    const enteredName = await askQuestion(rl, "Enter output file name [audio.mp3]: ");
    const outputName = safeMp3Name(enteredName || "audio.mp3");

    const ffmpegPath = findFfmpeg();
    if (!ffmpegPath) {
      console.error(`FFmpeg was not found. ${ffmpegInstallInstructions()}`);
      return 1;
    }

    let ytDlpPath;
    try {
      ytDlpPath = await ensureYtDlp();
    } catch (error) {
      console.error(`Could not install or start yt-dlp: ${readableDownloadError(error)}`);
      return 1;
    }

    console.log("Downloading audio and converting it to MP3...");
    try {
      await downloadAudio(url, outputName, ytDlpPath, ffmpegPath);
      return 0;
    } catch (error) {
      console.error(`\n${readableDownloadError(error)}`);
      return 1;
    }
  } finally {
    rl.close();
  }
}

main()
  .then((exitCode) => {
    process.exitCode = exitCode;
  })
  .catch((error) => {
    console.error(readableDownloadError(error));
    process.exitCode = 1;
  });
