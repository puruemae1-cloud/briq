#!/usr/bin/env python3
"""Offline tests for Instagram reel encode, guards, and upload fallbacks."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ig_reel_media import (  # noqa: E402
    generate_sample_reel,
    inspect,
    instagram_encode_args,
    prepare_instagram_reel,
)
from publish_guard import PublishGuardError, check_publish, record_publish  # noqa: E402
from publish_ig_reels import GraphClient, upload_reel  # noqa: E402
from youtube_shorts_meta import (  # noqa: E402
    instagram_caption_ok,
    product_url,
    youtube_shorts_description,
)


class FakeGraph(GraphClient):
    def __init__(self, script: list[dict]):
        super().__init__(token="test-token", ig_user="ig-user")
        self.script = list(script)
        self.calls: list[tuple] = []
        self.published = False

    def _next(self, kind: str) -> dict:
        if not self.script:
            raise AssertionError(f"unexpected Graph call: {kind}")
        step = self.script.pop(0)
        if step.get("kind") != kind:
            raise AssertionError(f"expected {step.get('kind')}, got {kind}")
        return step

    def request(self, method: str, path: str, data: dict | None = None, timeout: int | None = None):
        self.calls.append((method, path, data))
        if path.endswith("/media_publish"):
            self.published = True
            step = self._next("publish")
            return step["status"], step["body"]
        if method == "POST" and path.endswith("/media"):
            kind = "hosted" if data and data.get("video_url") else "resumable"
            step = self._next(kind)
            return step["status"], step["body"]
        if method == "GET":
            if self.script and self.script[0].get("kind") == "poll":
                step = self._next("poll")
                self.last_poll = step
                return step["status"], step["body"]
            if getattr(self, "last_poll", None):
                step = self.last_poll
                return step["status"], step["body"]
            raise AssertionError("unexpected poll")
        raise AssertionError(f"unhandled request {method} {path}")

    def rupload(self, uri: str, video: Path, timeout: int = 180) -> tuple[int, str]:
        self.calls.append(("POST", uri, {"file": str(video)}))
        step = self._next("rupload")
        return step["status"], step["body"]


def processing_failed_body() -> str:
    return json.dumps(
        {
            "debug_info": {
                "retriable": False,
                "type": "ProcessingFailedError",
                "message": "processing failed",
            }
        }
    )


class InstagramReelPreventionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_encode_args_use_48khz_stereo_aac(self) -> None:
        args = instagram_encode_args()
        joined = " ".join(args)
        self.assertIn("-ar 48000", joined)
        self.assertIn("-ac 2", joined)
        self.assertIn("-c:a aac", joined)
        self.assertIn("+faststart", joined)
        self.assertIn("yuv420p", joined)
        self.assertNotIn("96000", joined)

    def test_96khz_mono_source_is_normalized(self) -> None:
        src = self.dir / "draft-96k.mp4"
        dest = self.dir / "ready.mp4"
        generate_sample_reel(
            src,
            seconds=4,
            sample_rate=96000,
            channels=1,
            compatible=False,
        )
        before = inspect(src)
        self.assertFalse(before["ok"])
        self.assertTrue(
            any("48 kHz" in issue or "96000" in issue for issue in before["issues"]),
            before["issues"],
        )
        prepared = prepare_instagram_reel(src, dest)
        self.assertTrue(prepared["normalized"])
        after = inspect(dest)
        self.assertTrue(after["ok"], after["issues"])
        self.assertEqual(int(after["audio"]["sample_rate"]), 48000)
        self.assertEqual(int(after["audio"]["channels"]), 2)
        self.assertEqual(after["video"]["codec"], "h264")
        self.assertEqual(int(after["video"]["width"]), 1080)
        self.assertEqual(int(after["video"]["height"]), 1920)
        self.assertLess(after["atoms"].index("moov"), after["atoms"].index("mdat"))

    def test_compatible_file_is_copied_without_reencode_requirement(self) -> None:
        src = self.dir / "already.mp4"
        dest = self.dir / "copy.mp4"
        generate_sample_reel(src, seconds=4, compatible=True)
        before = inspect(src)
        self.assertTrue(before["ok"], before["issues"])
        prepared = prepare_instagram_reel(src, dest)
        self.assertFalse(prepared["normalized"])
        self.assertTrue(inspect(dest)["ok"])

    def test_processing_failed_then_finished_container_is_ready(self) -> None:
        video = self.dir / "reel.mp4"
        generate_sample_reel(video, seconds=4, compatible=True)
        client = FakeGraph(
            [
                {
                    "kind": "resumable",
                    "status": 200,
                    "body": {"id": "c1", "uri": "https://rupload.example/c1"},
                },
                {"kind": "rupload", "status": 400, "body": processing_failed_body()},
                {
                    "kind": "poll",
                    "status": 200,
                    "body": {"status_code": "FINISHED", "status": "Finished"},
                },
            ]
        )
        result = upload_reel(
            client,
            video=video,
            caption="카프리나 울 오버코트",
            poll_seconds=1,
            publish=False,
        )
        self.assertTrue(result["readyToPublish"])
        self.assertTrue(result["processingFailedError"])
        self.assertFalse(result["published"])
        self.assertFalse(client.published)
        self.assertEqual(result["containerId"], "c1")

    def test_processing_failed_in_progress_falls_back_to_hosted_url(self) -> None:
        video = self.dir / "reel.mp4"
        generate_sample_reel(video, seconds=4, compatible=True)
        client = FakeGraph(
            [
                {
                    "kind": "hosted",
                    "status": 400,
                    "body": {"error": {"message": "temporary hosted fetch miss"}},
                },
                {
                    "kind": "resumable",
                    "status": 200,
                    "body": {"id": "c-resumable", "uri": "https://rupload.example/c"},
                },
                {"kind": "rupload", "status": 400, "body": processing_failed_body()},
                {
                    "kind": "poll",
                    "status": 200,
                    "body": {"status_code": "IN_PROGRESS"},
                },
                {
                    "kind": "hosted",
                    "status": 200,
                    "body": {"id": "c-hosted"},
                },
                {
                    "kind": "poll",
                    "status": 200,
                    "body": {"status_code": "FINISHED"},
                },
            ]
        )
        result = upload_reel(
            client,
            video=video,
            caption="엘캡 쇼트 푸퍼",
            video_url="https://cdn.example/reel.mp4",
            poll_seconds=1,
            publish=False,
        )
        self.assertTrue(result["readyToPublish"])
        self.assertEqual(result["method"], "video_url_fallback")
        self.assertEqual(result["containerId"], "c-hosted")
        self.assertFalse(client.published)
        methods = [step.get("method") for step in result["attempts"]]
        self.assertIn("video_url_fallback", methods)

    def test_hosted_url_is_preferred_when_available(self) -> None:
        video = self.dir / "reel.mp4"
        generate_sample_reel(video, seconds=4, compatible=True)
        client = FakeGraph(
            [
                {"kind": "hosted", "status": 200, "body": {"id": "c-url"}},
                {
                    "kind": "poll",
                    "status": 200,
                    "body": {"status_code": "FINISHED"},
                },
            ]
        )
        result = upload_reel(
            client,
            video=video,
            caption="마이크로 트윌 파카",
            video_url="https://cdn.example/parka.mp4",
            poll_seconds=1,
            publish=False,
        )
        self.assertEqual(result["method"], "video_url")
        self.assertTrue(result["readyToPublish"])
        self.assertFalse(any(call[1].endswith("/media_publish") for call in client.calls))

    def test_failed_reel_does_not_create_photo_container(self) -> None:
        video = self.dir / "reel.mp4"
        generate_sample_reel(video, seconds=4, compatible=True)
        client = FakeGraph(
            [
                {
                    "kind": "resumable",
                    "status": 200,
                    "body": {"id": "c1", "uri": "https://rupload.example/c1"},
                },
                {"kind": "rupload", "status": 400, "body": processing_failed_body()},
                {
                    "kind": "poll",
                    "status": 200,
                    "body": {"status_code": "IN_PROGRESS"},
                },
            ]
        )
        result = upload_reel(
            client,
            video=video,
            caption="카프리나 울 오버코트",
            poll_seconds=1,
            publish=False,
        )
        self.assertFalse(result["readyToPublish"])
        self.assertIn("photo", result["error"])
        for _method, _path, data in client.calls:
            if isinstance(data, dict):
                self.assertNotEqual(data.get("media_type"), "IMAGE")
                self.assertNotIn("image_url", data)

    def test_duplicate_and_single_product_guards(self) -> None:
        ledger = self.dir / "ledger.json"
        check_publish(
            product_ids=["fl-boss-cafrina"],
            keyword="카프리나",
            ledger_path=ledger,
        )
        record_publish(
            product_id="fl-boss-cafrina",
            platform="instagram",
            ledger_path=ledger,
            keyword="카프리나",
            media_id="1799",
        )
        with self.assertRaises(PublishGuardError):
            check_publish(
                product_ids=["fl-boss-cafrina"],
                keyword="카프리나",
                ledger_path=ledger,
            )
        with self.assertRaises(PublishGuardError):
            check_publish(
                product_ids=["one", "two"],
                ledger_path=ledger,
            )

    def test_youtube_description_keeps_briq_product_link(self) -> None:
        product_id = "fl-stone-island-mens-micro-twill-hooded-parka-605114"
        description = youtube_shorts_description(
            product_id=product_id,
            name_ko="마이크로 트윌 파카",
            name_en="Micro Twill Hooded Parka",
        )
        url = product_url(product_id)
        self.assertIn(url, description)
        self.assertTrue(url.startswith("https://www.briq.kr/product/"))
        self.assertTrue(instagram_caption_ok("마이크로 트윌 파카 브릭에서 검색해 보세요"))
        self.assertFalse(instagram_caption_ok(f"see {url}"))


if __name__ == "__main__":
    unittest.main()
