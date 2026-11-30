# videos/

Put a lesson’s file here and point `video` at it from `data/lessons.json`.

```
videos/s1e01-what-is-machine-learning.mp4
```

```json
"video": "videos/s1e01-what-is-machine-learning.mp4"
```

The name does not have to match the slug. The path in `video` is what gets published. MP4 (H.264 + AAC) plays in current browsers. WebM works too.

GitHub rejects files over 100 MB, and Git LFS is not served by GitHub Pages: visitors would download a pointer file instead of the video. Keep the file under that limit, or host it somewhere else and put the URL in `video`. A public or unlisted YouTube URL is embedded. A private YouTube video is not. An `https` URL of the media file itself, for example on Cloudflare R2, is played in the same player as a local file.

`+faststart` puts the MP4 header at the front of the file so playback can begin before the download finishes:

```bash
ffmpeg -i master.mp4 -c:v libx264 -crf 23 -preset slow -c:a aac -b:a 128k -movflags +faststart videos/s1e01-what-is-machine-learning.mp4
```

Until `video` is set, or until a local path names a file that is not in the repo yet, the lesson page says the video is coming soon.
