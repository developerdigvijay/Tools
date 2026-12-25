"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const readline = require("readline");
const cliProgress = require("cli-progress");
const YTDlpWrap = require("yt-dlp-wrap").default;

const MAX_STDERR_BYTES = 16 * 1024;
const VALID_BITRATES = new Set(["128", "192", "256", "320"]);
const WINDOWS_RESERVED_NAMES = new Set([
  "CON", "PRN", "AUX", "NUL",
  ...Array.from({ length: 9 }, (_, i) => `COM${i + 1}`),
  ...Array.from({ length: 9 }, (_, i) => `LPT${i + 1}`),
]);

function usageText() {
  return [
    "Usage: node download_audio.js [url] [options]",
    "",
    "Options:",
    "  -o, --output <dir>       Output directory (default: downloads/output)",
    "  -n, --name <filename>    Custom MP3 filename for single-video downloads",
    "      --bitrate <kbps>     Audio bitrate: 128, 192, 256, or 320 (default: best VBR)",
    "      --playlist           Download the entire playlist",
    "      --no-playlist        Download only the linked video",
    "  -h, --help               Show this help message",
  ].join("\n");
}

function parseArgs(argv) {
  const options = {
    url: null,
    outputDir: path.resolve(__dirname, "output"),
    outputName: null,
    bitrate: null,
    playlistMode: null,
    help: false,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "-h" || arg === "--help") {
      options.help = true;
      continue;
    }
    if (arg === "--playlist") {
      if (options.playlistMode === "video") {
        throw new Error("Cannot combine --playlist and --no-playlist.");
      }
      options.playlistMode = "playlist";
      continue;
    }
    if (arg === "--no-playlist") {
      if (options.playlistMode === "playlist") {
        throw new Error("Cannot combine --playlist and --no-playlist.");
      }
      options.playlistMode = "video";
      continue;
    }
    if (arg === "-o" || arg === "--output") {
      const value = argv[i + 1];
      if (!value) {
        throw new Error(`Missing directory value for ${arg}.`);
      }
      options.outputDir = path.resolve(value);
      i += 1;
      continue;
    }
    if (arg === "-n" || arg === "--name") {
      const value = argv[i + 1];
      if (!value) {
        throw new Error(`Missing filename value for ${arg}.`);
      }
      options.outputName = value;
      i += 1;
      continue;
    }
    if (arg === "--bitrate") {
      const value = argv[i + 1];
      if (!value || !VALID_BITRATES.has(value)) {
        throw new Error("Bitrate must be one of: 128, 192, 256, 320.");
      }
      options.bitrate = value;
      i += 1;
      continue;
    }
    if (arg.startsWith("-")) {
      throw new Error(`Unknown option: ${arg}`);
    }
    if (options.url !== null) {
      throw new Error(`Unexpected extra argument: ${arg}`);
    }
    options.url = arg;
  }

  return options;
}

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

function ytDlpInstallInstructions() {
  if (process.platform === "win32") {
    return "Install yt-dlp with: python -m pip install -U yt-dlp (or winget install yt-dlp.yt-dlp)";
  }
  if (process.platform === "darwin") {
    return "Install yt-dlp with: brew install yt-dlp (or python3 -m pip install -U yt-dlp)";
  }
  return "Install yt-dlp with: python3 -m pip install -U yt-dlp";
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

function findYtDlp(options = {}) {
  const pathFinder = options.findOnPath || findOnPath;
  const executableCheck = options.isExecutable || isExecutable;
  const cachePath = options.cachePath || youtubeDlpCachePath();

  const fromPath = pathFinder("yt-dlp");
  if (fromPath) {
    return fromPath;
  }
  if (executableCheck(cachePath)) {
    return cachePath;
  }
  throw new Error(`yt-dlp was not found. ${ytDlpInstallInstructions()}`);
}

function normalizeYoutubeUrl(value) {
  const trimmed = String(value || "").trim();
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
  if (parsed.pathname.startsWith("/shorts/") || parsed.pathname.startsWith("/live/")) {
    return parsed.pathname.split("/").filter(Boolean).length >= 2 ? parsed.toString() : null;
  }
  return parsed.searchParams.has("list") ? parsed.toString() : null;
}

function isPlaylistUrl(url) {
  try {
    const parsed = new URL(url);
    return parsed.pathname === "/playlist" || parsed.searchParams.has("list");
  } catch {
    return false;
  }
}

function isPurePlaylistUrl(url) {
  try {
    const parsed = new URL(url);
    return parsed.pathname === "/playlist" && parsed.searchParams.has("list");
  } catch {
    return false;
  }
}

function safeMp3Name(value) {
  const raw = String(value || "").trim();
  const baseName = raw.split(/[\\/]/).pop()
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
    .replace(/[. ]+$/g, "")
    .trim();
  let stem = baseName.replace(/\.[^.]+$/, "").replace(/[. ]+$/g, "").trim() || "audio";
  if (stem.length > 180) {
    stem = stem.slice(0, 180).replace(/[. ]+$/g, "").trim() || "audio";
  }
  const firstLabel = stem.split(".", 1)[0].trim().toUpperCase();
  if (WINDOWS_RESERVED_NAMES.has(firstLabel)) {
    stem = `_${stem}`;
  }
  return `${stem}.mp3`;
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
  if (message.includes("yt-dlp was not found")) {
    return error.message;
  }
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
  if (message.includes("ffmpeg") || message.includes("postprocessing")) {
    return "FFmpeg could not convert the audio. Check that FFmpeg is installed and accessible.";
  }
  return "The audio download failed. Check the URL and try again.";
}

function appendBounded(buffer, chunk) {
  const next = buffer + String(chunk || "");
  if (next.length <= MAX_STDERR_BYTES) {
    return next;
  }
  return next.slice(next.length - MAX_STDERR_BYTES);
}

function runYtDlp(wrap, args, progressBar) {
  return new Promise((resolve, reject) => {
    const ytDlpJob = wrap.exec(args);
    let stderrData = "";
    let emittedError = null;
    let settled = false;

    const finishError = (err) => {
      if (settled) {
        return;
      }
      settled = true;
      const baseMessage = err && err.message ? err.message : String(err || "yt-dlp failed");
      const trimmedStderr = stderrData.trim();
      const combined = trimmedStderr && !baseMessage.includes(trimmedStderr)
        ? `${baseMessage}\n${trimmedStderr}`
        : baseMessage;
      reject(new Error(combined));
    };

    const finishSuccess = () => {
      if (settled) {
        return;
      }
      settled = true;
      resolve();
    };

    if (ytDlpJob.ytDlpProcess && ytDlpJob.ytDlpProcess.stderr) {
      ytDlpJob.ytDlpProcess.stderr.on("data", (chunk) => {
        stderrData = appendBounded(stderrData, chunk);
      });
    }

    ytDlpJob.on("progress", (progress) => {
      if (!progressBar) {
        return;
      }
      const percent = Number.isFinite(progress.percent)
        ? Math.max(0, Math.min(100, progress.percent))
        : 0;
      progressBar.update(percent, {
        speed: progress.currentSpeed || "starting",
        eta: progress.eta || "--",
      });
    });

    ytDlpJob.once("error", (error) => {
      emittedError = error;
      finishError(error);
    });

    ytDlpJob.once("close", (code) => {
      if (code === 0) {
        finishSuccess();
      } else {
        const message = emittedError
          ? emittedError.message
          : `yt-dlp exited with status ${code}`;
        finishError(new Error(message));
      }
    });
  });
}

function buildYtDlpArgs({ url, outputDir, outputName, playlistMode, bitrate, ffmpegPath }) {
  const isPlaylist = playlistMode === "playlist";
  const outputTemplate = isPlaylist
    ? path.join(outputDir, "%(playlist_index)03d - %(title)s.%(ext)s")
    : (outputName
      ? availableOutputPath(outputDir, safeMp3Name(outputName))
      : path.join(outputDir, "%(title)s.%(ext)s"));

  const args = [
    "--format", "bestaudio/best",
    "--extract-audio",
    "--audio-format", "mp3",
    "--audio-quality", bitrate ? `${bitrate}K` : "0",
    "--windows-filenames",
    "--trim-filenames", "180",
    "--ffmpeg-location", path.dirname(ffmpegPath),
    "--output", outputTemplate,
    isPlaylist ? "--yes-playlist" : "--no-playlist",
    "--no-overwrites",
    "--newline",
    "--no-colors",
    url,
  ];
  return { args, outputTemplate };
}

async function downloadAudio({
  url,
  outputDir,
  outputName,
  playlistMode,
  bitrate,
  binaryPath,
  ffmpegPath,
  wrapFactory,
}) {
  fs.mkdirSync(outputDir, { recursive: true });
  const progressBar = new cliProgress.SingleBar({
    format: " {bar} {percentage}% | {speed} | ETA {eta}s",
  }, cliProgress.Presets.shades_classic);
  progressBar.start(100, 0, { speed: "starting", eta: "--" });

  try {
    const wrap = wrapFactory ? wrapFactory(binaryPath) : new YTDlpWrap(binaryPath);
    const { args, outputTemplate } = buildYtDlpArgs({
      url,
      outputDir,
      outputName,
      playlistMode,
      bitrate,
      ffmpegPath,
    });
    await runYtDlp(wrap, args, progressBar);

    if (playlistMode !== "playlist" && outputName) {
      if (!fs.existsSync(outputTemplate) || fs.statSync(outputTemplate).size === 0) {
        throw new Error("The audio output file was not created or is empty.");
      }
      console.log(`\nSaved MP3: ${outputTemplate}`);
      return outputTemplate;
    }
    console.log(`\nSaved audio to: ${outputDir}`);
    return outputDir;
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

async function resolvePlaylistMode(url, requestedMode, rl) {
  if (requestedMode === "playlist" || requestedMode === "video") {
    return requestedMode;
  }
  if (!isPlaylistUrl(url)) {
    return "video";
  }
  if (isPurePlaylistUrl(url) || !rl) {
    return "playlist";
  }
  const answer = (await askQuestion(rl, "Playlist detected. Download (1) entire playlist or (2) single video [1]: ")).trim();
  return answer === "2" ? "video" : "playlist";
}

async function main(argv = process.argv.slice(2)) {
  let options;
  try {
    options = parseArgs(argv);
  } catch (error) {
    console.error(`${error.message}\n\n${usageText()}`);
    return 1;
  }

  if (options.help) {
    console.log(usageText());
    return 0;
  }

  let normalizedArgUrl = null;
  if (options.url) {
    normalizedArgUrl = normalizeYoutubeUrl(options.url);
    if (!normalizedArgUrl) {
      console.error("Please enter a valid YouTube video or playlist URL.");
      return 1;
    }
  }

  const interactive = !normalizedArgUrl
    || (options.playlistMode === null
      && isPlaylistUrl(normalizedArgUrl)
      && !isPurePlaylistUrl(normalizedArgUrl)
      && process.stdin.isTTY);
  const rl = interactive
    ? readline.createInterface({ input: process.stdin, output: process.stdout })
    : null;

  try {
    const url = normalizedArgUrl || await promptForUrl(rl);

    const playlistMode = await resolvePlaylistMode(url, options.playlistMode, rl);
    let outputName = options.outputName;
    if (!options.url && playlistMode !== "playlist" && !outputName && rl) {
      const enteredName = await askQuestion(rl, "Enter output file name (leave blank for video title): ");
      outputName = enteredName.trim() || null;
    }

    const ffmpegPath = findFfmpeg();
    if (!ffmpegPath) {
      console.error(`FFmpeg was not found. ${ffmpegInstallInstructions()}`);
      return 1;
    }

    let ytDlpPath;
    try {
      ytDlpPath = findYtDlp();
    } catch (error) {
      console.error(error.message);
      return 1;
    }

    console.log(playlistMode === "playlist"
      ? "Downloading playlist audio and converting to MP3..."
      : "Downloading audio and converting it to MP3...");
    try {
      await downloadAudio({
        url,
        outputDir: options.outputDir,
        outputName: playlistMode === "playlist" ? null : outputName,
        playlistMode,
        bitrate: options.bitrate,
        binaryPath: ytDlpPath,
        ffmpegPath,
      });
      return 0;
    } catch (error) {
      console.error(`\n${readableDownloadError(error)}`);
      return 1;
    }
  } finally {
    if (rl) {
      rl.close();
    }
  }
}

module.exports = {
  parseArgs,
  normalizeYoutubeUrl,
  isPlaylistUrl,
  isPurePlaylistUrl,
  safeMp3Name,
  availableOutputPath,
  readableDownloadError,
  findYtDlp,
  buildYtDlpArgs,
  runYtDlp,
  resolvePlaylistMode,
  downloadAudio,
  main,
};

if (require.main === module) {
  main()
    .then((exitCode) => {
      process.exitCode = exitCode;
    })
    .catch((error) => {
      console.error(readableDownloadError(error));
      process.exitCode = 1;
    });
}
