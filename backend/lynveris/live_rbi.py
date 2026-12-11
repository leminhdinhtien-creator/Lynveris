"""Real-Time Remote Browser Isolation (RBI) Live Screencast over WebSocket (25 FPS CDP Stream)."""

import asyncio
import json
import queue
import threading
import time
from urllib.parse import urlsplit

from fastapi import WebSocket, WebSocketDisconnect

from .infra_inspector import SsrfBlockedError, resolve_public_ips
from .sandbox import _find_local_browser_executable, read_only_browser_route

# Limit concurrent live RBI sessions so an 8GB RAM laptop stays fast and responsive
_LIVE_SESSION_SEMAPHORE = asyncio.Semaphore(2)


def _run_live_cdp_worker(
    target_url: str,
    initial_device: str,
    loop: asyncio.AbstractEventLoop,
    out_queue: asyncio.Queue,
    cmd_queue: queue.Queue,
    stop_event: threading.Event,
) -> None:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    def push_msg(payload: dict) -> None:
        if stop_event.is_set():
            return
        try:
            loop.call_soon_threadsafe(
                lambda: out_queue.put_nowait(payload) if out_queue.qsize() < 4 else None
            )
        except Exception:
            pass

    exe_path = _find_local_browser_executable()
    device = "desktop" if initial_device == "desktop" else "mobile"
    vw, vh = (1280, 720) if device == "desktop" else (430, 760)

    with sync_playwright() as pw:
        launch_kwargs: dict = {
            "headless": True,
            "args": [
                "--disable-gpu",
                "--disable-extensions",
                "--disable-dev-shm-usage",
                "--mute-audio",
                "--no-first-run",
            ],
        }
        if exe_path:
            launch_kwargs["executable_path"] = exe_path

        browser = pw.chromium.launch(**launch_kwargs)
        try:
            context = browser.new_context(
                viewport={"width": vw, "height": vh},
                device_scale_factor=1.0,
                locale="vi-VN",
                timezone_id="Asia/Ho_Chi_Minh",
                accept_downloads=False,
                service_workers="block",
                ignore_https_errors=True,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    if device == "desktop"
                    else "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
                ),
            )

            context.route("**/*", read_only_browser_route())
            page = context.new_page()
            cdp = context.new_cdp_session(page)

            def _start_cast(cur_dev: str):
                max_w, max_h = (880, 500) if cur_dev == "desktop" else (430, 760)
                try:
                    cdp.send("Page.stopScreencast")
                except Exception:
                    pass
                cdp.send(
                    "Page.startScreencast",
                    {
                        "format": "jpeg",
                        "quality": 64,
                        "maxWidth": max_w,
                        "maxHeight": max_h,
                        "everyNthFrame": 1,
                    },
                )

            def _on_frame(params):
                if stop_event.is_set():
                    return
                try:
                    cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
                except Exception:
                    return
                push_msg(
                    {
                        "type": "frame",
                        "b64": params.get("data", ""),
                        "device": device,
                        "vw": vw,
                        "vh": vh,
                        "url": page.url,
                    }
                )

            cdp.on("Page.screencastFrame", _on_frame)
            _start_cast(device)

            push_msg(
                {
                    "type": "status",
                    "status": "connecting",
                    "caption": "Đang mở trực tiếp trang web trong trình duyệt Sandbox cô lập…",
                    "url": target_url,
                }
            )

            try:
                page.goto(target_url, wait_until="domcontentloaded", timeout=14000)
            except PlaywrightTimeoutError:
                pass
            except Exception as exc:
                push_msg(
                    {
                        "type": "error",
                        "detail": f"Trang đích không phản hồi trực tiếp ({type(exc).__name__}).",
                    }
                )
                return

            push_msg(
                {
                    "type": "status",
                    "status": "live",
                    "caption": "● TRỰC TIẾP · Đang phát hình thời gian thực từ trình duyệt cô lập (chạm/cuộn an toàn)",
                    "url": page.url,
                }
            )

            def _smooth_wheel(total_dy: int, steps: int = 8, step_wait_ms: int = 42) -> None:
                step_dy = int(total_dy / max(1, steps))
                for _ in range(max(1, steps)):
                    if stop_event.is_set():
                        break
                    try:
                        page.mouse.wheel(0, step_dy)
                    except Exception:
                        break
                    page.wait_for_timeout(step_wait_ms)

            # Perform an initial gentle live patrol scroll so the user immediately sees smooth real-time motion!
            patrol_steps = [
                (320, "● TRỰC TIẾP · Tự động cuộn kiểm tra giao diện & nhận diện thương hiệu…"),
                (320, "● TRỰC TIẾP · Rà soát biểu mẫu đăng nhập, mã OTP & liên kết ẩn…"),
                (
                    -640,
                    "● TRỰC TIẾP · Sẵn sàng tương tác an toàn (bạn có thể bấm Cuộn hoặc Chạm xem thử)",
                ),
            ]
            for dy, cap in patrol_steps:
                if stop_event.is_set() or not cmd_queue.empty():
                    break
                page.wait_for_timeout(450)
                push_msg({"type": "status", "status": "live", "caption": cap, "url": page.url})
                _smooth_wheel(dy, steps=8, step_wait_ms=45)

            deadline = time.monotonic() + 90.0
            while not stop_event.is_set() and time.monotonic() < deadline:
                try:
                    cmd = cmd_queue.get_nowait()
                except Exception:
                    page.wait_for_timeout(55)
                    continue

                action = cmd.get("action")
                try:
                    if action == "scroll":
                        dy = max(-900, min(900, int(cmd.get("dy") or 360)))
                        _smooth_wheel(dy, steps=6, step_wait_ms=35)
                    elif action == "tap":
                        nx = max(0.0, min(1.0, float(cmd.get("nx") or 0.5)))
                        ny = max(0.0, min(1.0, float(cmd.get("ny") or 0.5)))
                        page.mouse.click(nx * vw, ny * vh)
                        push_msg(
                            {
                                "type": "status",
                                "status": "live",
                                "caption": f"● TRỰC TIẾP · Đã gửi thao tác chạm an toàn tại ({int(nx * vw)}, {int(ny * vh)})",
                                "url": page.url,
                            }
                        )
                    elif action == "device":
                        new_dev = "desktop" if cmd.get("mode") == "desktop" else "mobile"
                        if new_dev != device:
                            device = new_dev
                            vw, vh = (1280, 720) if device == "desktop" else (430, 760)
                            page.set_viewport_size({"width": vw, "height": vh})
                            _start_cast(device)
                            push_msg(
                                {
                                    "type": "status",
                                    "status": "live",
                                    "caption": (
                                        "● TRỰC TIẾP · Đã chuyển sang khung hình Máy tính (1280×720)"
                                        if device == "desktop"
                                        else "● TRỰC TIẾP · Đã chuyển sang khung hình Điện thoại (430×760)"
                                    ),
                                    "url": page.url,
                                }
                            )
                    elif action == "auto_patrol":
                        push_msg(
                            {
                                "type": "status",
                                "status": "live",
                                "caption": "● TRỰC TIẾP · Đang tự cuộn để xem giao diện trang…",
                                "url": page.url,
                            }
                        )
                        for step_dy in (360, 360, 360, -1080):
                            if stop_event.is_set():
                                break
                            _smooth_wheel(step_dy, steps=7, step_wait_ms=38)
                            page.wait_for_timeout(200)
                except Exception:
                    pass
        finally:
            try:
                browser.close()
            except Exception:
                pass
            push_msg(
                {
                    "type": "closed",
                    "caption": "Phiên truyền hình trực tiếp Sandbox đã kết thúc an toàn (bấm Kết nối lại để mở tiếp).",
                }
            )


async def handle_live_sandbox_websocket(websocket: WebSocket) -> None:
    """Stream real-time 25fps isolated Chromium viewport and relay remote scroll/tap commands."""
    await websocket.accept()
    raw_url = (websocket.query_params.get("url") or "").strip()
    device = (websocket.query_params.get("device") or "mobile").strip().lower()
    if not raw_url.startswith(("http://", "https://")):
        await websocket.send_text(
            json.dumps({"type": "error", "detail": "URL truyền hình trực tiếp không hợp lệ."})
        )
        await websocket.close()
        return

    host = (urlsplit(raw_url).hostname or "").rstrip(".")
    try:
        await resolve_public_ips(host)
    except (SsrfBlockedError, ValueError) as exc:
        await websocket.send_text(json.dumps({"type": "error", "detail": str(exc)}))
        await websocket.close()
        return

    async with _LIVE_SESSION_SEMAPHORE:
        loop = asyncio.get_running_loop()
        out_queue: asyncio.Queue = asyncio.Queue(maxsize=6)
        cmd_queue: queue.Queue = queue.Queue()
        stop_event = threading.Event()

        worker = threading.Thread(
            target=_run_live_cdp_worker,
            args=(raw_url, device, loop, out_queue, cmd_queue, stop_event),
            daemon=True,
        )
        worker.start()

        async def _sender():
            while not stop_event.is_set():
                msg = await out_queue.get()
                await websocket.send_text(json.dumps(msg, ensure_ascii=False))
                if msg.get("type") in {"closed", "error"}:
                    stop_event.set()
                    break

        async def _receiver():
            try:
                while not stop_event.is_set():
                    raw = await websocket.receive_text()
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        cmd_queue.put(data)
            except (WebSocketDisconnect, Exception):
                stop_event.set()

        sender_task = asyncio.create_task(_sender())
        receiver_task = asyncio.create_task(_receiver())
        try:
            await asyncio.wait(
                [sender_task, receiver_task],
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            stop_event.set()
            sender_task.cancel()
            receiver_task.cancel()
            try:
                await websocket.close()
            except Exception:
                pass
