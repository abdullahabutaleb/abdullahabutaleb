# Amber Lamplight

Original pixel artwork for Abdullah AbuTaleb’s profile README. The room is a self-contained SVG with CSS motion, a static reduced-motion composition, and no browser JavaScript. The three lines in `README.md` are the public profile copy.

## Local preview

Run from the project root with Python 3.11 or newer and system timezone data.

```sh
python3 -B -m unittest discover -s studio/tests
python3 -B -m studio.generate --snapshot studio/preview-snapshot.json --output build/room.svg
```

Open `build/room.svg` in a browser. The sample uses public StudyMate AI commits, the repository’s public language ranking, and the captured Open-Meteo observation for Amman at 17:45 on 3 December 2026. For a current render, omit `--snapshot`. `studio/art/room.svg` contains the original room and sprite layers. `studio/room.py` controls the window, monitor, shelf, clock and motion timing.

## Refresh and publishing

The workflow is prepared for the public `abdullahabutaleb/abdullahabutaleb` profile repository. Publish and enable it only after approval. Once enabled on the default branch, run **Refresh Amber Lamplight** manually for the initial image. The run creates `studio-assets` if needed and writes only `room.svg` there. Later runs update that branch every 20 minutes and skip identical output. GitHub’s built-in workflow token writes the image. The public reads use no token or API key.

The window uses [Open-Meteo](https://open-meteo.com/) model data for a noncommercial profile. It follows Open-Meteo’s day/night flag and weather codes. The analog clock shows the `Asia/Amman` time recorded at refresh. A delayed run or GitHub image cache can make the display lag. GitHub may also disable a scheduled workflow after 60 days of repository inactivity.

The monitor uses up to two recent commits by the account, from the default branches of its public, non-fork repositories. The shelf shows up to three languages ranked by GitHub’s language byte counts across those repositories. The profile repository is excluded. Temporary source failures render neutral weather or activity while the other source and the clock continue to work.
