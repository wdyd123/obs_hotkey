"""
obs_controller.py
通过 WebSocket 控制 OBS Studio（协议 v5.x，适用于 OBS 28+）
"""
import asyncio
import base64
import concurrent.futures
import hashlib
import json
import threading
import time

import websockets


class OBSController:
    """OBS WebSocket 控制器"""

    def __init__(self, host="localhost", port=4455, password=""):
        self.host = host
        self.port = port
        self.password = password
        self.ws = None
        self._loop = None
        self._thread = None
        self._msg_id = 0
        self._futures = {}
        self._connected = False
        self._recording = False
        self._lock = threading.Lock()

    # ── 连接与认证 ────────────────────────────────────────────────────────────

    def start(self):
        """启动 WebSocket 连接（阻塞等待最多 5 秒）"""
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        for _ in range(50):
            if self._connected:
                return True
            time.sleep(0.1)
        print("[OBS] 连接超时")
        return False

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._connect())

    async def _connect(self):
        uri = f"ws://{self.host}:{self.port}"
        try:
            self.ws = await websockets.connect(uri)

            hello = json.loads(await self.ws.recv())
            if hello.get("op") != 0:
                print(f"[OBS] 未收到 Hello (op={hello.get('op')})")
                return
            print(f"[OBS] 已连接，OBS v{hello['d'].get('obsWebSocketVersion', '?')}")

            identify_data = {"rpcVersion": 1}
            auth_info = hello["d"].get("authentication")
            if auth_info and self.password:
                identify_data["authentication"] = self._make_auth(
                    self.password, auth_info["salt"], auth_info["challenge"]
                )
            await self.ws.send(json.dumps({"op": 1, "d": identify_data}))

            resp = json.loads(await self.ws.recv())
            if resp.get("op") == 2:
                self._connected = True
                print("[OBS] 认证成功")
            else:
                print(f"[OBS] 认证失败: {resp}")
                return

            await self._message_loop()

        except ConnectionRefusedError:
            print(f"[OBS] 连接被拒绝 ({uri})")
        except Exception as e:
            print(f"[OBS] 连接异常: {e}")

    async def _message_loop(self):
        """接收 OBS 的响应和事件"""
        while self._connected:
            try:
                msg = await asyncio.wait_for(self.ws.recv(), timeout=1.0)
                data = json.loads(msg)
                op = data.get("op")

                if op == 7:  # RequestResponse
                    rid = data["d"].get("requestId")
                    fut = self._futures.pop(rid, None)
                    if fut and not fut.done():
                        fut.set_result(data["d"])

                elif op == 5:  # Event
                    evt = data["d"].get("eventType", "")
                    if evt == "RecordStarted":
                        self._recording = True
                    elif evt == "RecordStopped":
                        self._recording = False

            except asyncio.TimeoutError:
                continue
            except websockets.exceptions.ConnectionClosed:
                print("[OBS] 连接已断开")
                self._connected = False
                break
            except Exception as e:
                print(f"[OBS] 消息循环异常: {e}")
                self._connected = False
                break

    @staticmethod
    def _make_auth(password, salt, challenge):
        secret = base64.b64encode(
            hashlib.sha256((password + salt).encode("utf-8")).digest()
        ).decode()
        return base64.b64encode(
            hashlib.sha256((secret + challenge).encode("utf-8")).digest()
        ).decode()

    # ── 请求发送 ──────────────────────────────────────────────────────────────

    def _req(self, request_type, request_data=None, timeout=6):
        """发送 OBS WebSocket 请求并阻塞等待响应"""
        if not self._connected or not self._loop:
            return None

        self._msg_id += 1
        rid = str(self._msg_id)
        payload = {"op": 6, "d": {"requestType": request_type, "requestId": rid}}
        if request_data:
            payload["d"]["requestData"] = request_data

        future = concurrent.futures.Future()
        self._futures[rid] = future

        asyncio.run_coroutine_threadsafe(
            self._send_payload(payload), self._loop
        )

        try:
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            self._futures.pop(rid, None)
            print(f"[OBS] 请求超时: {request_type}")
            return None
        except Exception as e:
            self._futures.pop(rid, None)
            print(f"[OBS] 请求异常: {e}")
            return None

    async def _send_payload(self, payload):
        try:
            await self.ws.send(json.dumps(payload))
        except Exception as e:
            rid = payload["d"].get("requestId")
            fut = self._futures.pop(rid, None)
            if fut and not fut.done():
                fut.set_exception(e)

    def _req_ok(self, resp):
        """检查请求是否成功"""
        return (
            resp
            and isinstance(resp, dict)
            and resp.get("requestStatus", {}).get("result", False)
        )

    # ── 录制控制 ──────────────────────────────────────────────────────────────

    def start_recording(self):
        """开始录制"""
        if self._recording:
            return False
        # 给 OBS 时间渲染采集源的第一帧
        time.sleep(2.0)
        resp = self._req("StartRecord")
        ok = self._req_ok(resp)
        if ok:
            self._recording = True
            print("[OBS] ▶ 录制开始")
        else:
            status = resp.get("requestStatus", {}) if resp else {}
            print(f"[OBS] 录制启动失败: {status.get('comment', 'unknown')}")
        return ok

    def stop_recording(self):
        """停止录制"""
        if not self._recording:
            return False
        resp = self._req("StopRecord")
        ok = self._req_ok(resp)
        if ok:
            self._recording = False
            print("[OBS] ■ 录制停止")
        else:
            print(f"[OBS] 录制停止失败")
        return ok

    @property
    def is_recording(self):
        return self._recording

    @property
    def connected(self):
        return self._connected

    # ── 场景 & 源管理 ─────────────────────────────────────────────────────────

    def setup_scene(self, scene_name, source_name):
        """确保场景和采集源存在（启动时调用一次）"""
        # 确保场景存在
        resp = self._req("GetSceneList")
        if self._req_ok(resp):
            scenes = resp.get("responseData", {}).get("scenes", [])
            names = [s["sceneName"] for s in scenes]
            if scene_name not in names:
                self._req("CreateScene", {"sceneName": scene_name})

        # 检查源是否已存在
        resp = self._req("GetSceneItemId", {
            "sceneName": scene_name,
            "sourceName": source_name,
        })
        if self._req_ok(resp):
            print(f"[OBS] 使用已有采集源: {source_name}")
            return True

        # 创建新源
        resp = self._req("CreateInput", {
            "sceneName": scene_name,
            "inputName": source_name,
            "inputKind": "window_capture",
            "inputSettings": {
                "priority": 1,
                "client_area": False,
                "cursor": False,
                "method": 2,
            },
            "sceneItemEnabled": True,
        })
        if self._req_ok(resp):
            print(f"[OBS] 已创建采集源: {source_name}")
            return True
        print("[OBS] 创建采集源失败")
        return False

    def switch_scene(self, scene_name):
        """切换到指定场景"""
        resp = self._req("SetCurrentProgramScene", {"sceneName": scene_name})
        return self._req_ok(resp)

    def update_window(self, scene_name, source_name, window_str):
        """更新采集源的目标窗口，并强制重新初始化采集"""
        # 1. 先隐藏源（停止采集）
        item_id = self._get_item_id(scene_name, source_name)
        if item_id:
            self._req("SetSceneItemEnabled", {
                "sceneName": scene_name,
                "sceneItemId": item_id,
                "sceneItemEnabled": False,
            })

        # 2. 更新窗口设置
        resp = self._req("SetInputSettings", {
            "inputName": source_name,
            "inputSettings": {
                "window": window_str,
                "priority": 1,
                "client_area": False,
                "cursor": False,
                "method": 2,
            },
        })
        ok = self._req_ok(resp)
        if not ok:
            status = resp.get("requestStatus", {}) if resp else {}
            print(f"[OBS] 更新窗口失败: {status.get('comment', 'unknown')}")

        # 3. 重新显示源（强制 OBS 重新初始化采集）
        if item_id:
            self._req("SetSceneItemEnabled", {
                "sceneName": scene_name,
                "sceneItemId": item_id,
                "sceneItemEnabled": True,
            })

        return ok

    def _get_item_id(self, scene_name, source_name):
        """获取场景项 ID"""
        resp = self._req("GetSceneItemId", {
            "sceneName": scene_name,
            "sourceName": source_name,
        })
        if self._req_ok(resp):
            return resp["responseData"]["sceneItemId"]
        return None
