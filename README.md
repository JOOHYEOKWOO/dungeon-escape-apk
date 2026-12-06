# dungeon-escape-apk

The game uses the bundled Korean UI font at `assets/GowunDodum-Regular.ttf`.
Keep the `assets` directory alongside the Python game files when running the
game or packaging the APK so the same font is available on desktop and Android.
The font is distributed under the SIL Open Font License in `assets/OFL.txt`.
The Android build uses a fullscreen display and adapts the dungeon layout and
touch controls to the current screen orientation. The title screen shows
`Dungeon Escape`.

## Run in GitHub Codespaces

Create a Codespace from the `joohyeokwoo-polish-game-screen-text` branch and
rebuild its container when prompted. The dev container installs pygame-ce and
starts a private noVNC display on port 6080. Open port 6080 from the Ports tab,
then visit `/vnc.html?autoconnect=true&resize=scale` on its forwarded URL.

Run the game in the Codespaces terminal with:

```bash
python main.py
```