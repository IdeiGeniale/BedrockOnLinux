# BedrockOnLinux
Play Minecraft: Bedrock Edition on Linux!

---

## Requirements
You need to install Waydroid and Weston yourself for the BedrockOnLinux app to actually launch Minecraft Bedrock (and play).

How to install Waydroid and Weston:

Ubuntu / Debian / Linux Mint / Pop!_OS:
``` sudo apt update && sudo apt install -y curl ca-certificates weston && curl -fsSL https://repo.waydro.id | sudo bash && sudo apt install -y waydroid && sudo waydroid init -s VANILLA && sudo systemctl enable --now waydroid-container ```

Fedora-based operating systems:
``` sudo dnf install -y waydroid weston && sudo waydroid init -s VANILLA && sudo systemctl enable --now waydroid-container ```

Arch and Arch-based operating systems:
``` sudo pacman -Syu --needed waydroid weston && sudo waydroid init -s VANILLA && sudo systemctl enable --now waydroid-container ```

---

## How to use

Download and open the AppImage, and select the APK you want to install. After that's done, click Play and enjoy!

---

## Disclaimer
This program requires you have your own APK and that it was obtained legally. I am not responsible for any legal consequences arising from the unlawful acquisition of Minecraft, as this program does NOT redistribute Minecraft in any way, shape or form. This program just installs and runs the app for you.

---

## License
This program is licensed under the GNU General Public License, which allows you to to copy, inspect, change and redistribute my code, but you will need to credit me, but you will need to redistribute it with the same license, and you aren't allowed to add extra restrictions (like NDAs). I am also not legally responsible for anyone that gets infected by a third-party's modified version of my code. You also need to keep the license text and copyright notices present.

Not affiliated with Mojang or Microsoft.
---
