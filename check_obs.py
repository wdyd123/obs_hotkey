"""诊断脚本：检查 OBS 源状态和可用的窗口列表"""
import asyncio, json, base64, hashlib, websockets

async def check():
    ws = await websockets.connect("ws://localhost:4455")
    hello = json.loads(await ws.recv())
    auth = hello["d"].get("authentication")
    identify = {"rpcVersion": 1}
    if auth:
        s = base64.b64encode(hashlib.sha256(("123456" + auth["salt"]).encode()).digest()).decode()
        identify["authentication"] = base64.b64encode(hashlib.sha256((s + auth["challenge"]).encode()).digest()).decode()
    await ws.send(json.dumps({"op": 1, "d": identify}))
    resp = json.loads(await ws.recv())
    if resp.get("op") != 2:
        print("Auth failed"); return

    async def req(rtype, rid, data=None):
        payload = {"op": 6, "d": {"requestType": rtype, "requestId": rid}}
        if data:
            payload["d"]["requestData"] = data
        await ws.send(json.dumps(payload))
        r = json.loads(await ws.recv())
        while r.get("d", {}).get("requestId") != rid:
            r = json.loads(await ws.recv())
        return r["d"]

    # 1. Our source's actual settings
    print("=== _obs_hotkey_capture settings ===")
    r = await req("GetInputSettings", "1", {"inputName": "_obs_hotkey_capture"})
    status = r.get("requestStatus", {})
    if status.get("result"):
        settings = r.get("responseData", {}).get("inputSettings", {})
        for k, v in sorted(settings.items()):
            print(f"  {k}: {v!r}")
    else:
        print(f"  FAILED: {status.get('comment', '')}")

    # 2. Get default settings for window_capture
    print("\n=== window_capture default settings ===")
    r2 = await req("GetInputDefaultSettings", "2", {"inputKind": "window_capture"})
    if r2.get("requestStatus", {}).get("result"):
        defaults = r2.get("responseData", {}).get("defaultSettings", {})
        for k, v in sorted(defaults.items()):
            print(f"  {k}: {v!r}")
    else:
        print(f"  FAILED: {r2.get('requestStatus', {}).get('comment', '')}")

    # 3. List all input kinds available
    print("\n=== Available input kinds ===")
    r3 = await req("GetInputKindList", "3")
    if r3.get("requestStatus", {}).get("result"):
        kinds = r3.get("responseData", {}).get("inputKinds", [])
        for k in sorted(kinds):
            if "window" in k.lower() or "capture" in k.lower() or "screen" in k.lower() or "display" in k.lower():
                print(f"  {k}")
    
    # 4. Check source properties via GetSourceActive
    print("\n=== Source active status ===")
    r4 = await req("GetSourceActive", "4", {
        "sourceName": "_obs_hotkey_capture",
        "sourceType": "window_capture"
    })
    if r4.get("requestStatus", {}).get("result"):
        resp_data = r4.get("responseData", {})
        for k, v in sorted(resp_data.items()):
            print(f"  {k}: {v!r}")
    else:
        print(f"  FAILED: {r4.get('requestStatus', {}).get('comment', '')}")

    # 5. Get scene item transform info
    print("\n=== Scene item info ===")
    r5 = await req("GetSceneItemId", "5", {
        "sceneName": "Record Active Window",
        "sourceName": "_obs_hotkey_capture"
    })
    if r5.get("requestStatus", {}).get("result"):
        item_id = r5["responseData"]["sceneItemId"]
        print(f"  sceneItemId: {item_id}")
        
        r6 = await req("GetSceneItemTransform", "6", {
            "sceneName": "Record Active Window",
            "sceneItemId": item_id
        })
        if r6.get("requestStatus", {}).get("result"):
            transform = r6.get("responseData", {}).get("sceneItemTransform", {})
            for k, v in sorted(transform.items()):
                print(f"  {k}: {v!r}")
    else:
        print(f"  FAILED: {r5.get('requestStatus', {}).get('comment', '')}")

    await ws.close()

asyncio.run(check())
