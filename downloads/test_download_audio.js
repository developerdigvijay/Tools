"use strict";

const assert = require("assert");
const { EventEmitter } = require("events");
const fs = require("fs");
const os = require("os");
const path = require("path");

const downloader = require("./download_audio");

function makeFakeEmitter({ stderrChunks = [], emitError = null, closeCode = 0, progressEvents = [] }) {
  const emitter = new EventEmitter();
  const stderr = new EventEmitter();
  emitter.ytDlpProcess = { stderr };

  setImmediate(() => {
    for (const chunk of stderrChunks) {
      stderr.emit("data", Buffer.from(chunk));
    }
    for (const progress of progressEvents) {
      emitter.emit("progress", progress);
    }
    if (emitError) {
      emitter.emit("error", emitError);
    }
    emitter.emit("close", closeCode);
  });

  return emitter;
}

async function runTests() {
  // 1. parseArgs
  const parsed = downloader.parseArgs([
    "https://www.youtube.com/playlist?list=PL123",
    "--output", "custom_out",
    "--bitrate", "320",
    "--playlist",
  ]);
  assert.strictEqual(parsed.url, "https://www.youtube.com/playlist?list=PL123");
  assert.strictEqual(parsed.outputDir, path.resolve("custom_out"));
  assert.strictEqual(parsed.bitrate, "320");
  assert.strictEqual(parsed.playlistMode, "playlist");
  assert.strictEqual(downloader.parseArgs(["--help"]).help, true);
  assert.throws(() => downloader.parseArgs(["--playlist", "--no-playlist"]));
  assert.throws(() => downloader.parseArgs(["--bitrate", "999"]));
  assert.throws(() => downloader.parseArgs(["--unknown"]));
  assert.throws(() => downloader.parseArgs(["https://youtu.be/a", "extra"]));

  // 2. URL & playlist helpers
  assert.strictEqual(
    downloader.normalizeYoutubeUrl("youtu.be/dQw4w9WgXcQ"),
    "https://youtu.be/dQw4w9WgXcQ"
  );
  assert.strictEqual(
    downloader.normalizeYoutubeUrl("https://www.youtube.com/live/abc123"),
    "https://www.youtube.com/live/abc123"
  );
  assert.strictEqual(downloader.normalizeYoutubeUrl("https://example.com/watch?v=abc"), null);
  assert.strictEqual(downloader.isPlaylistUrl("https://www.youtube.com/watch?v=a&list=PL1"), true);
  assert.strictEqual(downloader.isPurePlaylistUrl("https://www.youtube.com/playlist?list=PL1"), true);
  assert.strictEqual(downloader.isPurePlaylistUrl("https://www.youtube.com/watch?v=a&list=PL1"), false);

  // 3. safeMp3Name reserved Windows names and invalid chars
  assert.strictEqual(downloader.safeMp3Name("CON"), "_CON.mp3");
  assert.strictEqual(downloader.safeMp3Name("nul.txt"), "_nul.mp3");
  assert.strictEqual(downloader.safeMp3Name("a:b?c.wav"), "a_b_c.mp3");
  assert.strictEqual(downloader.safeMp3Name("   "), "audio.mp3");

  // 4. findYtDlp refuses unverified auto-download when missing
  assert.throws(
    () => downloader.findYtDlp({
      findOnPath: () => null,
      isExecutable: () => false,
      cachePath: path.join(os.tmpdir(), "nonexistent-yt-dlp.exe"),
    }),
    /yt-dlp was not found/
  );
  assert.strictEqual(
    downloader.findYtDlp({
      findOnPath: () => "C:\\tools\\yt-dlp.exe",
      isExecutable: () => false,
    }),
    "C:\\tools\\yt-dlp.exe"
  );

  // 5. buildYtDlpArgs handles playlists, single videos, bitrates, Windows flags
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "dl-audio-test-"));
  try {
    const playlistBuilt = downloader.buildYtDlpArgs({
      url: "https://www.youtube.com/playlist?list=PL1",
      outputDir: tempDir,
      outputName: null,
      playlistMode: "playlist",
      bitrate: "256",
      ffmpegPath: "C:\\ffmpeg\\bin\\ffmpeg.exe",
    });
    assert.ok(playlistBuilt.args.includes("--yes-playlist"));
    assert.ok(!playlistBuilt.args.includes("--no-playlist"));
    assert.ok(playlistBuilt.args.includes("--windows-filenames"));
    assert.ok(playlistBuilt.args.includes("--trim-filenames"));
    assert.ok(playlistBuilt.args.includes("--no-overwrites"));
    assert.ok(playlistBuilt.args.includes("256K"));
    assert.ok(playlistBuilt.outputTemplate.includes("%(playlist_index)03d"));

    const existing = path.join(tempDir, "song.mp3");
    fs.writeFileSync(existing, "x");
    const singleBuilt = downloader.buildYtDlpArgs({
      url: "https://youtu.be/abc",
      outputDir: tempDir,
      outputName: "song",
      playlistMode: "video",
      bitrate: null,
      ffmpegPath: "C:\\ffmpeg\\bin\\ffmpeg.exe",
    });
    assert.ok(singleBuilt.args.includes("--no-playlist"));
    assert.strictEqual(singleBuilt.outputTemplate, path.join(tempDir, "song (1).mp3"));

    // 6. runYtDlp captures stderr so readableDownloadError works
    const cases = [
      ["ERROR: Video unavailable in your region", "This video is unavailable or restricted."],
      ["ERROR: Private video. Sign in if you've been granted access", "This video is private or requires an account."],
      ["ERROR: Connection timed out", "Network error. Check your internet connection and try again."],
      ["ERROR: Permission denied", "Permission denied while saving the audio file."],
      ["ERROR: Postprocessing: ffmpeg not found", "FFmpeg could not convert the audio. Check that FFmpeg is installed and accessible."],
    ];
    for (const [stderrLine, expected] of cases) {
      let caught = null;
      try {
        await downloader.runYtDlp(
          { exec: () => makeFakeEmitter({ stderrChunks: [stderrLine], closeCode: 1 }) },
          ["--dummy"],
          null
        );
      } catch (err) {
        caught = err;
      }
      assert.ok(caught, `Expected error for ${stderrLine}`);
      assert.strictEqual(downloader.readableDownloadError(caught), expected);
    }

    // 7. runYtDlp resolves on exit code 0 and reports progress
    const updates = [];
    await downloader.runYtDlp(
      {
        exec: () => makeFakeEmitter({
          progressEvents: [{ percent: 55, currentSpeed: "1MiB/s", eta: "4" }],
          closeCode: 0,
        }),
      },
      ["--dummy"],
      { update: (percent, meta) => updates.push({ percent, meta }) }
    );
    assert.strictEqual(updates.length, 1);
    assert.strictEqual(updates[0].percent, 55);

    // 8. downloadAudio end-to-end with fake wrapFactory
    const savedPath = await downloader.downloadAudio({
      url: "https://youtu.be/abc",
      outputDir: tempDir,
      outputName: "track",
      playlistMode: "video",
      bitrate: "192",
      binaryPath: "yt-dlp",
      ffmpegPath: "C:\\ffmpeg\\bin\\ffmpeg.exe",
      wrapFactory: () => ({
        exec: (args) => {
          const outIdx = args.indexOf("--output");
          fs.writeFileSync(args[outIdx + 1], "mp3data");
          return makeFakeEmitter({ closeCode: 0 });
        },
      }),
    });
    assert.strictEqual(fs.readFileSync(savedPath, "utf8"), "mp3data");

    // 9. resolvePlaylistMode
    assert.strictEqual(
      await downloader.resolvePlaylistMode("https://www.youtube.com/playlist?list=PL1", null, null),
      "playlist"
    );
    assert.strictEqual(
      await downloader.resolvePlaylistMode("https://www.youtube.com/playlist?list=PL1", "video", null),
      "video"
    );
    assert.strictEqual(
      await downloader.resolvePlaylistMode("https://youtu.be/abc", null, null),
      "video"
    );
  } finally {
    fs.rmSync(tempDir, { recursive: true, force: true });
  }

  console.log("All download_audio.js assertions passed.");
}

runTests().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
