# swe2mle.com

The site for swe2mle: animated machine learning tutorials for software engineers.

Lessons are listed in [`data/lessons.json`](data/lessons.json). `python3 scripts/build.py` turns that file into the pages in `dist/`. A lesson with no video yet shows a coming-soon frame.

## Add a video

1. Add the file under [`videos/`](videos/README.md), or upload it to YouTube or something like Cloudflare R2.
2. Set that lesson’s `video` field.
3. Push to `main`. The Pages workflow publishes the site.

`video` is one of:

| Value | What the page does |
|---|---|
| `null` | Coming soon |
| `"videos/s1e01-what-is-machine-learning.mp4"` | HTML5 player, file from this repo |
| `"https://cdn.example.com/s1e01.mp4"` | HTML5 player, file at that URL |
| `"https://www.youtube.com/watch?v=…"` or `"https://youtu.be/…"` | YouTube embed |

A public or unlisted YouTube video embeds. A private one does not. Shorts and `/embed/` URLs work too.

Optional fields, both local paths or `https` URLs:

- `poster` — image shown before playback
- `captions` — a WebVTT file, attached as an English caption track

Lessons are shown in the order they appear under their series. Series are shown in the order of the `series` array. To add a lesson, append an object in that order:

```json
{
  "slug": "s1e01-what-is-machine-learning",
  "series": "1",
  "episode": 1,
  "title": "What is machine learning?",
  "description": "Inputs and outputs determine the function.",
  "video": null
}
```

`slug` is the page URL: `/lessons/s1e01-what-is-machine-learning/`. Lowercase words, separated by hyphens. `part` is optional and groups lessons under a heading inside a series.

GitHub rejects a file over 100 MB. Git LFS is not a way around that here: GitHub Pages does not serve LFS objects, so a visitor would get the pointer text instead of the video. Keep the MP4 small, or host it elsewhere and use a URL. See [videos/README.md](videos/README.md) for an ffmpeg line that puts the MP4 header at the front of the file.

## Local preview

```bash
python3 scripts/build.py
python3 -m http.server -d dist
```

Then open <http://localhost:8000>. `make preview` does both. The build uses only the Python standard library.

## DNS for swe2mle.com

At the registrar, for the apex:

| Type | Host | Value |
|---|---|---|
| A | `@` | `185.199.108.153` |
| A | `@` | `185.199.109.153` |
| A | `@` | `185.199.110.153` |
| A | `@` | `185.199.111.153` |
| AAAA | `@` | `2606:50c0:8000::153` |
| AAAA | `@` | `2606:50c0:8001::153` |
| AAAA | `@` | `2606:50c0:8002::153` |
| AAAA | `@` | `2606:50c0:8003::153` |
| CNAME | `www` | `mitchspano.github.io` |

In the repository: Settings → Pages → Build and deployment → Source: **GitHub Actions**. The workflow is [`.github/workflows/pages.yml`](.github/workflows/pages.yml). [`CNAME`](CNAME) already contains `swe2mle.com`; after the first deploy, set the custom domain to `swe2mle.com` if Pages has not picked that up, then turn on **Enforce HTTPS**. The certificate is issued only after the DNS records answer, so the checkbox stays disabled until then.

GitHub’s own notes on these records: [Managing a custom domain for your GitHub Pages site](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).

## Layout

```
data/lessons.json     curriculum, and where each video is
videos/               mp4 files, when they live in the repo
scripts/build.py      writes dist/
css/site.css
assets/               fonts, icon, social image
CNAME                 swe2mle.com
```

The look matches the lesson videos: the `#090A18` background, the violet haze along the bottom, Space Grotesk, and the `swe2mle` wordmark.
