# Client Studio — Dream Sales Jobs Shorts

A local dashboard for the whole client Short workflow, separate from AgentOS.
It runs on this computer (`127.0.0.1:3838`), is not reachable from the internet, and **never posts anything**.
Optional: Settings > Phone access opens it to phones on the same home Wi-Fi, after an 8-digit access code (off by default).

## Starting it
- **Windows:** double-click **`Start Client Studio.bat`**. The black window is the server; close it to stop the dashboard.
- **Mac:** the first time, double-click **`Install Client Studio.command`** (right-click → Open). The installer asks before
  every download and only installs into your user folder (no admin password). After that, double-click **`Start Client Studio.command`**.

The browser opens at http://127.0.0.1:3838.

Something wrong? Open **Setup & help** in the dashboard: a readiness checklist, the update button, and a button to save a diagnostics file.

## Workflow
1. **+ New Short**: enter a topic and a source link (e.g. a dreamsalesjobs.com page). The AI reads the source and drafts a script.
   You can watch it work in the dark log box.
   Under **Written by** you can tick more than one AI to compare drafts (see below).
2. **Script**: check the voice-over, the on-screen text, and the table of facts + sources.
   - Something missing? Write it under "Ask … for a revision" → **Send revision**.
   - Happy with it → **Approve script**.
3. **Background photos** are found by themselves: a free public-domain photo that fits the scene, or else a picture made by
   Antigravity. To change one, click **Find another picture**, or choose it yourself. On Unsplash: right-click the photo → *Copy image address* → paste it into the box → **Approve & download**.
   Or upload your own file. Every photo is cropped to 1080×1920 automatically.
4. **Render**: one button (about 3–5 minutes): voice → video → QC → caption pack.
5. **Review the video**: play it and look at the QC frame sheet (late or cut-off text?). If something must change, ask for a
   revision and render again. Looks good → **Approve video**.
6. **Captions**: every platform has a **Copy** button. When posting, turn on the AI-content label.

An approved video is never overwritten: before a re-render, a copy is saved as `out/<slug>-approved-vN.mp4`.

Text posts (**X & text posts**) work the same way: AI draft → automatic client-rule check → edit or revise → approve.
Everything approved is collected under **Ready to post**, where each platform is marked as posted by hand.

## Where the files are
Code and content are kept apart: updating the code never touches the content.

| What | Where |
|---|---|
| Dashboard code + video engine | this folder (`engine/` = the Remotion video engine) |
| All client content (work folder) | `~/ClientStudio` (Windows: `C:\Users\<name>\ClientStudio`) |
| Briefs (scripts) | `ClientStudio/briefs/<slug>.json` |
| Videos, QC, captions | `ClientStudio/out/` |
| Photos / voice | `ClientStudio/public/images/<slug>/`, `ClientStudio/public/audio/<slug>/` |
| Dashboard state, plan, posts, logs | `ClientStudio/data/` |

## The AI that writes (Antigravity, Claude or Codex)
Choose it in **Settings → AI agent**. The dashboard uses the account already signed in on this computer (no API key is stored).
The **Test** button checks that the agent works.

- **Claude** (Anthropic): paid Claude plan.
- **Antigravity** (Google, command `agy`): personal Google account with a free weekly quota. It runs read-only: it sends its
  text back to the dashboard, which checks and saves it.
- **Codex** (OpenAI): supported, not tested with a real account yet. (Gemini CLI was removed: Gemini models come with Antigravity.)

**Compare mode:** in the New Short / New post dialog, tick two or more agents under **Written by**. Each writes its own draft from
the same sources at the same time. The drafts appear side by side; **Use this draft** keeps one and deletes the others
(**Discard all drafts** deletes all). Each agent uses its own quota.

Safety is enforced by the dashboard, not by the agent: every time it writes, the agent works in a temporary folder holding the
rules, the template, the source pages (already downloaded by the dashboard) and copies of the files it may change. When it is
done, the dashboard takes only the requested files, checks them, and saves them itself. The temporary folder is then deleted.
The agent cannot render, download, post, install or delete anything. Those only happen through buttons you click.

## Not built yet
- Automatic posting. Waiting for the choice of service (Upload-Post / Blotato / official APIs); every post will always ask for confirmation.
