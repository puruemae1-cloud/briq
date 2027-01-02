# Briq Shorts / Instagram workflow

The live shop repo now carries the Instagram-compatible encode, preflight, and
publish guards. Local VO builders on the owner iMac may still live beside this
folder; they must emit Instagram files through the repo encoder.

## Generate Instagram reels

Encode every Instagram file from the start, or immediately after the draft
builder, with:

```bash
python3 scripts/encode_ig_reel.py path/to/draft.mp4 -o path/to/reel-ig.mp4
```

Required output: H.264 High, yuv420p, 1080x1920, 30 fps, closed GOP, AAC LC
48 kHz stereo, 128 kbps, `moov` before `mdat`. Do not ship AAC 96 kHz mono.

## Preflight

```bash
python3 scripts/ig_reel_preflight.py path/to/reel-ig.mp4 --out-dir ./ig-ready
```

This never publishes.

## Publish one product

Host the normalized reel and `poster.jpg` on a public HTTPS URL, then:

```bash
python3 scripts/publish_guard.py check --product-id PRODUCT_ID --keyword "검색어"
python3 scripts/publish_ig_reels.py \
  --product-id PRODUCT_ID \
  --keyword "검색어" \
  --video path/to/reel-ig.mp4 \
  --video-url https://PUBLIC/reel-ig.mp4 \
  --cover-url https://PUBLIC/poster.jpg \
  --caption "캡션 without https links"
```

The command above is a dry run. Add `--publish` only when the owner asked to
post. One product per run. Duplicate product ids and keywords are refused.

If resumable upload returns `ProcessingFailedError`, the publisher polls that
container and does not re-send the same bytes. If the container is not
`FINISHED`, it creates a new reel container with `video_url`. It does not
publish a photo post as a substitute.

## YouTube

Keep the Briq product URL in the Shorts description:

```bash
python3 scripts/youtube_shorts_meta.py \
  --product-id PRODUCT_ID \
  --brand "Brand" \
  --name-ko "한글 상품명"
```

## Offline tests

```bash
python3 tests/test_ig_reel_prevention.py
```

Tests generate sample media with ffmpeg. They do not call Instagram or YouTube.
