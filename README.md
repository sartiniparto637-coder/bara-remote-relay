# BARA REMOTE RELAY

WebSocket relay prototype for BARA REMOTE.

## Deploy on Render

1. Upload these files to the root of a GitHub repository.
2. Create a new Web Service on Render.
3. Connect the repository.
4. Render detects render.yaml.
5. Deploy.

## Current protocol

PC creates a room:
{"type":"create","role":"pc"}

Phone requests a room:
{"type":"join","role":"phone","room":"123456"}

Phone approves:
{"type":"approved"}

Phone rejects:
{"type":"rejected"}

Disconnect:
{"type":"disconnect"}

## Important

This is a pairing prototype, not a production remote-control service.
It does not yet forward screen frames or mouse/keyboard input.
Do not use it for unauthorized access.
