#!/usr/bin/env python3
"""Publish one Briq Instagram reel with encode checks and upload fallbacks.

Default mode is a dry run: validate and normalize the local file, print the
plan, and never call Graph. Pass --publish only when the owner asked to post.

Upload order:
1. Prefer a public HTTPS video_url container when --video-url is set.
2. Otherwise use a resumable rupload of the local file.
3. If rupload returns HTTP 400 ProcessingFailedError, poll the same container.
   Publish only if that container is FINISHED. Do not re-send bytes to it.
4. If the container is not FINISHED, create a new container with video_url
   when a hosted URL is available. Stay on a reel. Never fall back to a photo
   post unless --allow-photo-fallback is passed, which this workflow leaves off.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ig_reel_media import prepare_instagram_reel  # noqa: E402
from publish_guard import (  # noqa: E402
    DEFAULT_LEDGER,
    PublishGuardError,
    check_publish,
    record_publish,
)
from youtube_shorts_meta import instagram_caption_ok  # noqa: E402

GRAPH = "https://graph.facebook.com/v21.0"
DEFAULT_IG_USER = "17841459842402055"


class GraphClient:
    def __init__(self, token: str, ig_user: str = DEFAULT_IG_USER, timeout: int = 90):
        self.token = token
        self.ig_user = ig_user
        self.timeout = timeout

    def request(self, method: str, path: str, data: dict | None = None, timeout: int | None = None):
        url = path if path.startswith("https://") else f"{GRAPH}/{path}"
        body = None
        headers = {"Authorization": "Bearer " + self.token}
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                parsed = json.loads(raw) if raw else {}
                return resp.status, parsed
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"raw": raw[:800]}
            return exc.code, parsed

    def rupload(self, uri: str, video: Path, timeout: int = 180) -> tuple[int, str]:
        data = video.read_bytes()
        req = urllib.request.Request(
            uri,
            data=data,
            headers={
                "Authorization": "OAuth " + self.token,
                "offset": "0",
                "file_size": str(len(data)),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")


def token_from_env(env_path: Path | None) -> str:
    env_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    if env_token:
        return env_token
    if env_path and env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("INSTAGRAM_ACCESS_TOKEN="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise SystemExit("missing Instagram token")


def is_processing_failed(status: int, body: str) -> bool:
    return status == 400 and "ProcessingFailedError" in (body or "")


def poll_container(client: GraphClient, container_id: str, seconds: int = 180, interval: float = 5) -> dict:
    deadline = time.time() + max(seconds, 0)
    last: dict = {}
    while True:
        status, info = client.request(
            "GET",
            f"{container_id}?fields=status_code,status,video_status",
        )
        last = {"http": status, **info}
        code = info.get("status_code")
        if code in {"FINISHED", "ERROR", "EXPIRED", "PUBLISHED"}:
            return last
        if time.time() >= deadline:
            return last
        time.sleep(interval)


def create_hosted_container(
    client: GraphClient,
    *,
    video_url: str,
    caption: str,
    cover_url: str = "",
) -> tuple[int, dict]:
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
    }
    if cover_url:
        payload["cover_url"] = cover_url
    return client.request("POST", f"{client.ig_user}/media", payload)


def create_resumable_container(
    client: GraphClient,
    *,
    caption: str,
    cover_url: str = "",
) -> tuple[int, dict]:
    payload = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true",
    }
    if cover_url:
        payload["cover_url"] = cover_url
    return client.request("POST", f"{client.ig_user}/media", payload)


def publish_container(client: GraphClient, container_id: str) -> tuple[int, dict]:
    return client.request(
        "POST",
        f"{client.ig_user}/media_publish",
        {"creation_id": container_id},
    )


def wait_until_finished(client: GraphClient, container_id: str, seconds: int) -> dict:
    polled = poll_container(client, container_id, seconds=seconds)
    return polled


def upload_reel(
    client: GraphClient,
    *,
    video: Path,
    caption: str,
    video_url: str = "",
    cover_url: str = "",
    poll_seconds: int = 180,
    publish: bool = False,
) -> dict:
    """Upload one reel. media_publish runs only when publish=True."""
    attempts: list[dict] = []

    def finish(container_id: str, method: str) -> dict:
        polled = wait_until_finished(client, container_id, poll_seconds)
        result = {
            "method": method,
            "containerId": container_id,
            "container": polled,
            "readyToPublish": polled.get("status_code") == "FINISHED",
            "published": False,
        }
        if result["readyToPublish"] and publish:
            status, body = publish_container(client, container_id)
            result["publishHttp"] = status
            result["publishResponse"] = body
            result["published"] = status == 200 and bool(body.get("id"))
            result["mediaId"] = body.get("id")
        return result

    if video_url:
        status, created = create_hosted_container(
            client, video_url=video_url, caption=caption, cover_url=cover_url
        )
        attempts.append({"method": "video_url", "http": status, "response": created})
        if status == 200 and created.get("id"):
            result = finish(created["id"], "video_url")
            result["attempts"] = attempts
            return result
        # Hosted URL failed to create a container; try local resumable next.

    status, created = create_resumable_container(
        client, caption=caption, cover_url=cover_url
    )
    attempts.append({"method": "resumable_container", "http": status, "response": created})
    if status != 200 or not created.get("id") or not created.get("uri"):
        return {
            "readyToPublish": False,
            "published": False,
            "attempts": attempts,
            "error": "could not create resumable container",
        }

    container_id = created["id"]
    upload_status, upload_body = client.rupload(created["uri"], video)
    processing_failed = is_processing_failed(upload_status, upload_body)
    attempts.append(
        {
            "method": "rupload",
            "http": upload_status,
            "body": upload_body[:800],
            "processingFailedError": processing_failed,
            "containerId": container_id,
        }
    )

    if upload_status == 200 or processing_failed:
        polled = wait_until_finished(client, container_id, poll_seconds)
        attempts.append({"method": "poll_resumable", "container": polled})
        if polled.get("status_code") == "FINISHED":
            result = {
                "method": "resumable",
                "containerId": container_id,
                "container": polled,
                "readyToPublish": True,
                "published": False,
                "processingFailedError": processing_failed,
                "attempts": attempts,
            }
            if publish:
                pub_status, pub_body = publish_container(client, container_id)
                result["publishHttp"] = pub_status
                result["publishResponse"] = pub_body
                result["published"] = pub_status == 200 and bool(pub_body.get("id"))
                result["mediaId"] = pub_body.get("id")
            return result

    if video_url:
        status, created = create_hosted_container(
            client, video_url=video_url, caption=caption, cover_url=cover_url
        )
        attempts.append(
            {
                "method": "video_url_fallback",
                "http": status,
                "response": created,
                "note": "new container after resumable processing failure",
            }
        )
        if status == 200 and created.get("id"):
            result = finish(created["id"], "video_url_fallback")
            result["attempts"] = attempts
            result["processingFailedError"] = processing_failed
            return result

    return {
        "readyToPublish": False,
        "published": False,
        "processingFailedError": processing_failed,
        "attempts": attempts,
        "error": (
            "reel container did not finish; host the normalized file at a public "
            "HTTPS URL and retry as a reel. Do not publish a photo post."
        ),
    }


def prepare_video(src: Path, out_dir: Path) -> dict:
    dest = out_dir / (src.stem + "-ig.mp4")
    prepared = prepare_instagram_reel(src, dest)
    if not prepared["prepared"]["ok"]:
        raise SystemExit(
            "normalized reel is still incompatible: "
            + "; ".join(prepared["prepared"]["issues"])
        )
    return prepared


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product-id", action="append", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--caption", required=True)
    parser.add_argument("--keyword", default="")
    parser.add_argument("--video-url", default="")
    parser.add_argument("--cover-url", default="")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    parser.add_argument("--env", default=str(ROOT / ".env.local"))
    parser.add_argument("--ig-user", default=DEFAULT_IG_USER)
    parser.add_argument("--poll-seconds", type=int, default=180)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--allow-replace", action="store_true")
    parser.add_argument(
        "--allow-photo-fallback",
        action="store_true",
        help="Disabled by default. Photo posts hid failed Flannels reels 5, 8, and 10.",
    )
    args = parser.parse_args(argv)

    if args.allow_photo_fallback:
        raise SystemExit(
            "photo fallback is disabled; publish the same product as a reel"
        )
    if not instagram_caption_ok(args.caption):
        raise SystemExit("Instagram captions must not include http(s) URLs")

    try:
        guard = check_publish(
            product_ids=args.product_id,
            keyword=args.keyword,
            platform="instagram",
            ledger_path=Path(args.ledger),
            allow_replace=args.allow_replace,
        )
    except PublishGuardError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    src = Path(args.video)
    out_dir = Path(args.out_dir) if args.out_dir else src.parent / "ig-ready"
    prepared = prepare_video(src, out_dir)
    plan = {
        "dryRun": not args.publish,
        "guard": guard,
        "source": prepared["source"],
        "prepared": prepared["prepared"],
        "normalized": prepared["normalized"],
        "video": prepared["path"],
        "videoUrl": args.video_url,
        "preferHostedUrl": bool(args.video_url),
        "photoFallback": False,
    }
    if not args.publish:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    token = token_from_env(Path(args.env) if args.env else None)
    client = GraphClient(token, ig_user=args.ig_user)
    result = upload_reel(
        client,
        video=Path(prepared["path"]),
        caption=args.caption,
        video_url=args.video_url,
        cover_url=args.cover_url,
        poll_seconds=args.poll_seconds,
        publish=True,
    )
    plan["upload"] = result
    if result.get("published"):
        record_publish(
            product_id=guard["productId"],
            platform="instagram",
            ledger_path=Path(args.ledger),
            keyword=args.keyword,
            media_id=result.get("mediaId") or "",
            extra={"method": result.get("method"), "video": prepared["path"]},
        )
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
