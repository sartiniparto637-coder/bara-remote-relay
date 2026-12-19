import asyncio
import json
import os
import secrets
import time
import logging
from dataclasses import dataclass, field

import websockets
from websockets.exceptions import ConnectionClosed

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("BARA-RELAY")

ROOM_TTL = 300
MAX_ROOMS = 200
ROOMS = {}
LOCK = asyncio.Lock()

@dataclass
class Room:
    code: str
    pc: object
    created: float = field(default_factory=time.time)
    phone: object = None
    approved: bool = False

def new_code():
    for _ in range(100):
        code = str(secrets.randbelow(900000) + 100000)
        if code not in ROOMS:
            return code
    raise RuntimeError("Unable to create room")

async def send(ws, payload):
    await ws.send(json.dumps(payload))

async def remove_room(code):
    async with LOCK:
        return ROOMS.pop(code, None)

async def handler(ws):
    room_code = None
    role = None

    try:
        async for raw in ws:
            if isinstance(raw, bytes):
                # Binary media forwarding will be added with the
                # authenticated phone client in a later version.
                continue

            try:
                data = json.loads(raw)
            except Exception:
                await send(ws, {"type": "invalid_message"})
                continue

            action = data.get("type")

            if action == "create" and data.get("role") == "pc":
                async with LOCK:
                    if len(ROOMS) >= MAX_ROOMS:
                        await send(ws, {"type": "server_full"})
                        continue

                    room_code = new_code()
                    role = "pc"
                    ROOMS[room_code] = Room(room_code, ws)

                log.info("Room created: %s", room_code)
                await send(ws, {
                    "type": "room_created",
                    "room": room_code
                })

            elif action == "join" and data.get("role") == "phone":
                code = str(data.get("room", ""))
                if not code.isdigit() or len(code) != 6:
                    await send(ws, {"type": "invalid_room"})
                    continue

                async with LOCK:
                    room = ROOMS.get(code)
                    if not room or room.phone:
                        room = None
                    else:
                        room.phone = ws
                        room_code = code
                        role = "phone"

                if not room:
                    await send(ws, {"type": "room_unavailable"})
                    continue

                await send(ws, {"type": "waiting_for_approval"})
                await send(room.pc, {"type": "phone_joined"})
                log.info("Phone requested room %s", code)

            elif action == "approved" and role == "phone":
                async with LOCK:
                    room = ROOMS.get(room_code)
                    valid = room and room.phone is ws

                if valid:
                    room.approved = True
                    await send(room.pc, {"type": "approved"})
                    await send(ws, {"type": "approved"})

            elif action == "rejected" and role == "phone":
                room = ROOMS.get(room_code)
                if room and room.phone is ws:
                    await send(room.pc, {"type": "rejected"})
                    await remove_room(room_code)
                    break

            elif action == "disconnect":
                break

            else:
                await send(ws, {"type": "unsupported_action"})

    except ConnectionClosed:
        pass
    except Exception:
        log.exception("Client handler error")
    finally:
        if room_code:
            room = ROOMS.get(room_code)
            if room:
                if role == "pc":
                    if room.phone:
                        try:
                            await send(room.phone, {"type": "pc_disconnected"})
                            await room.phone.close()
                        except Exception:
                            pass
                    await remove_room(room_code)

                elif role == "phone" and room.phone is ws:
                    room.phone = None
                    room.approved = False
                    try:
                        await send(room.pc, {"type": "phone_disconnected"})
                    except Exception:
                        await remove_room(room_code)

async def cleanup():
    while True:
        now = time.time()
        expired = []

        async with LOCK:
            for code, room in list(ROOMS.items()):
                if now - room.created > ROOM_TTL:
                    expired.append(ROOMS.pop(code))

        for room in expired:
            for client in (room.pc, room.phone):
                if client:
                    try:
                        await send(client, {"type": "room_expired"})
                        await client.close()
                    except Exception:
                        pass

        await asyncio.sleep(10)

async def main():
    port = int(os.environ.get("PORT", "8765"))
    asyncio.create_task(cleanup())

    log.info("BARA REMOTE RELAY starting on port %s", port)

    async with websockets.serve(
        handler,
        "0.0.0.0",
        port,
        ping_interval=20,
        ping_timeout=20,
        max_size=1024 * 1024,
        compression=None
    ):
        log.info("Relay server ready")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
