# Example Output

This folder contains one complete skill generated from an openly licensed conference talk:

- Directory: [`yt-shpilevoy-atomic-git/`](yt-shpilevoy-atomic-git/)
- Source talk: *An Efficient Git Workflow For High-Stakes Projects* by Vladislav Shpilevoy (FOSDEM 2026, 44:55)
- Event page: https://fosdem.org/2026/schedule/event/3VNNBK-efficient-git-for-high-stakes/
- Recording: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm
- Transcript: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.vtt
- License of source talk: Creative Commons Attribution 4.0 International (CC BY 4.0)

## Why `SKILL.example.md` instead of `SKILL.md`

Agent skill loaders and `npx skills add` scan repositories for `SKILL.md` files. Naming the sample entry file `SKILL.example.md` prevents tools from registering this example as a second installable skill alongside the root `youtube-to-skill` converter.
