# Disconnect button fix

This package fixes the ESP32 Disconnect button layout and backend API.

Changes:
- Chat ESP32 device controls are now one clean row: IP select + Connect + Disconnect.
- Added `/api/disconnect-esp32` route.
- Added `/api/auth-disconnect-esp32` route for login/register use if needed.
- Disconnect releases the selected ESP32 IP, clears decoded Morse text, and turns physical blue LED off through UNSELECTED/close socket behavior.
