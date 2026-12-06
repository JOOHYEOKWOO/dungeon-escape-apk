# dungeon-escape-apk

The game uses the bundled Korean UI font at `assets/GowunDodum-Regular.ttf`.
Keep the `assets` directory alongside the Python game files when running the
game or packaging the APK so the same font is available on desktop and Android.
The font is distributed under the SIL Open Font License in `assets/OFL.txt`.
The Android build uses a fullscreen display and adapts the dungeon layout and
touch controls to the current screen orientation. The title screen shows
`Dungeon Escape`.

## Install on an Android phone

The Android APK is built automatically by GitHub Actions whenever this branch
is updated. To download it:

1. Open the repository on GitHub and select **Actions**.
2. Open the latest successful **Build Android APK** run.
3. Under **Artifacts**, download **Dungeon-Escape-APK** and extract the ZIP.
4. Transfer the `.apk` file inside to the phone and open it.
5. If Android asks, allow your browser or file manager to install unknown apps,
   then tap **Install**.

The APK includes the game, pygame-ce runtime, and bundled Korean font. It does
not require Python or a separate pygame installation. This debug APK targets
64-bit ARM Android devices. The build artifact is available for 30 days.

To run the build again, use **Actions** → **Build Android APK** → **Run
workflow**.

## Run in GitHub Codespaces

Create a Codespace from the `joohyeokwoo-polish-game-screen-text` branch and
rebuild its container when prompted. The dev container installs pygame-ce and
starts a private noVNC display on port 6080. Open port 6080 from the Ports tab,
then visit `/vnc.html?autoconnect=true&resize=scale` on its forwarded URL.

Run the game in the Codespaces terminal with:

```bash
python main.py
```