# Publishing this project on GitHub — a complete beginner's guide

This guide takes you from zero to a **public GitHub repository**, a **live demo
anyone can click**, an **"About this project" panel**, and **versioned releases
(v1.0.0, v1.1.0, v1.1.1)** — with **no prior GitHub experience assumed**. Expect
it to take about 30–45 minutes.

You do **not** need to be a programmer. If you can download a file, unzip it, and
click buttons on a website, you can do this.

---

## 0. What you'll end up with

- A public page like `https://github.com/DL508/vc-qr-attendance`
- A clickable live demo at `https://DL508.github.io/vc-qr-attendance/`
- A filled-in **About** box (description, website, topics)
- Three **Releases** people can download: v1.0.0, v1.1.0, v1.1.1
- Green **CI** checkmarks showing the tests pass

*(Everywhere you see `DL508`, that's your GitHub username — it's already filled in
for you. If you use a different username, substitute it.)*

### A 30-second vocabulary

| Word | Plain meaning |
| --- | --- |
| **Repository (repo)** | A project folder on GitHub (code + history). |
| **Commit** | A saved snapshot of the project at a point in time. |
| **Push** | Upload your commits from your computer to GitHub. |
| **Tag** | A label on a commit marking a version, e.g. `v1.1.0`. |
| **Release** | A polished, downloadable version built from a tag, with notes. |
| **GitHub Pages** | Free website hosting built into GitHub — how the demo goes live. |
| **CI (Actions)** | Robots that run the tests automatically on every change. |

---

## 1. Before you start

You have two files from this project (pick the one that matches your path below):

- **`vc-qr-attendance-git-repo.zip`** — the project *with its history and
  version tags already inside*. Use this for **Path A or B** (recommended).
- **`vc-qr-attendance-source.zip`** — just the files, no history. Use this
  only for **Path C** (browser upload).

**Create a free GitHub account first** if you don't have one:

1. Go to <https://github.com> and click **Sign up**.
2. Enter an email, password, and a username (e.g. `DL508`). Verify your email.
3. The free plan is all you need (public repos and GitHub Pages are free).

---

## 2. Choose how you'll upload — pick ONE path

| Path | Best for | Keeps version history & tags? |
| --- | --- | --- |
| **A. GitHub Desktop** (recommended) | No command line; point-and-click | ✅ Yes |
| **B. Command line (git)** | Comfortable with a terminal | ✅ Yes |
| **C. Browser upload** | Absolute simplest, no installs | ❌ No (you'll add tags by hand) |

If unsure, use **Path A**. Then everyone converges at **Step 5** (About),
**Step 6** (live demo), and **Step 7** (releases).

---

## 3 · Path A — GitHub Desktop (recommended, no command line)

GitHub Desktop is a free app that does the technical parts for you.

1. **Install it** from <https://desktop.github.com> and open it.
2. **Sign in**: `File → Options → Accounts → Sign in` with your GitHub account.
3. **Unzip** `vc-qr-attendance-git-repo.zip` somewhere easy to find (e.g.
   your Desktop). You'll get a folder named `vc-qr-attendance`.
4. In GitHub Desktop: **`File → Add local repository…`**, choose that folder, and
   click **Add repository**. (If it warns the folder "is not a Git repository,"
   you unzipped the wrong file — use the `-git-repo` zip, not `-source`.)
5. Click **Publish repository** (top bar).
   - **Name:** `vc-qr-attendance`
   - **Description:** *Open-source QR check-in/out kiosk for Veracross schools.*
   - **Uncheck** "Keep this code private" ✅ (it must be **public** for the free
     demo hosting and releases).
   - Click **Publish repository**.
6. **Push the version tags** (so your releases work later). In the top menu:
   **`Repository → Push`**. GitHub Desktop pushes your commits *and* the tags
   (`v1.0.0`, `v1.1.0`, `v1.1.1`) together. If you don't see the tags on GitHub
   later, open the **History** tab, and use **`Repository → Push`** again.

Your code is now on GitHub. **Jump to Step 5.**

---

## 4 · Path B — Command line (git)

Use this if you're comfortable in a terminal.

1. **Install git** from <https://git-scm.com/downloads> (accept the defaults).
2. **Unzip** `vc-qr-attendance-git-repo.zip` and open a terminal in that
   folder:
   - Windows: right-click the folder → *Open in Terminal* (or *Git Bash Here*).
   - macOS: open **Terminal**, type `cd ` (with a space), drag the folder in, press Enter.
3. **Create an empty repo on GitHub**: on <https://github.com>, click the **+**
   (top-right) → **New repository**. Name it `vc-qr-attendance`, choose
   **Public**, and **do not** add a README, license, or .gitignore (this project
   already has them). Click **Create repository**.
4. **Connect and push** (copy-paste, then press Enter after each line):
   ```bash
   git remote add origin https://github.com/DL508/vc-qr-attendance.git
   git branch -M main
   git push -u origin main
   git push origin --tags        # <- uploads v1.0.0, v1.1.0, v1.1.1
   ```
   When prompted to sign in, a browser window opens — approve it. (If it asks for
   a password in the terminal, use a **Personal Access Token** instead of your
   account password: GitHub → *Settings → Developer settings → Personal access
   tokens → Tokens (classic) → Generate new token*, tick **repo**, and paste the
   token as the password.)

Your code and tags are now on GitHub. **Jump to Step 5.**

---

## 5 · Path C — Browser upload (simplest, no installs)

This is the easiest but loses the saved history, so you'll create the version
tags by hand in Step 7. Use `vc-qr-attendance-source.zip`.

1. **Unzip** `vc-qr-attendance-source.zip`. You'll get a folder of files.
2. On <https://github.com>, click **+** → **New repository**. Name it
   `vc-qr-attendance`, choose **Public**, **don't** add any files, and
   click **Create repository**.
3. On the new empty repo page, click **uploading an existing file** (a link in
   the middle of the page).
4. **Drag the contents** of the unzipped folder into the browser window (select
   everything *inside* the folder, not the folder itself). Wait for them to
   finish uploading.
5. At the bottom, in the commit box, type `Initial commit` and click **Commit
   changes**.

> Browser upload can struggle with many files at once. If some are missing,
> repeat the **Add file → Upload files** step for the leftover folders
> (`middleware/`, `ios-app/`, `qr-generator/`, `demo/`, `docs/`).

Your files are now on GitHub (without history). Continue to Step 5 below; you'll
create tags manually in Step 7.

---

## 6. Set the "About this project" panel

This is the summary box on the top-right of your repository page.

1. Open your repo: `https://github.com/DL508/vc-qr-attendance`.
2. Click the **⚙️ gear icon** next to **About** (top-right).
3. Fill in:
   - **Description** (paste this):
     > Open-source QR check-in/out kiosk for Veracross schools — students scan an iPad badge on arrival/departure and their Daily Attendance updates in Veracross in real time.
   - **Website**: `https://DL508.github.io/vc-qr-attendance/`
     *(this link goes live after Step 7 — you can set it now anyway)*
   - **Topics** (type each, press Enter after each):
     `veracross` `attendance` `qr-code` `sis` `school` `ios` `swiftui`
     `fastapi` `kiosk` `education` `edtech` `real-time` `self-hosted`
     `open-source` `dashboard` `notifications`
4. Tick **Use your GitHub Pages website** if offered (after Step 7), and leave
   **Releases** and **Packages** checked so they show in the sidebar.
5. Click **Save changes**.

The ready-to-paste versions of all of the above are in
[`docs/ABOUT.md`](docs/ABOUT.md).

---

## 7. Put the demo online with GitHub Pages

This makes `demo/kiosk-simulator.html` and `demo/dashboard-demo.html` public, with
a friendly landing page at the root.

1. In your repo, click the **Settings** tab (top of the page).
2. In the left sidebar, under **Code and automation**, click **Pages**.
3. Under **Build and deployment → Source**, choose **Deploy from a branch**.
4. Under **Branch**, pick **`main`** and the **`/ (root)`** folder, then click
   **Save**.
5. Wait about 1–2 minutes, then refresh the Pages settings page. A banner shows:
   *"Your site is live at `https://DL508.github.io/vc-qr-attendance/`."*

**Your public demo links:**

- Landing page: `https://DL508.github.io/vc-qr-attendance/`
- Kiosk demo: `https://DL508.github.io/vc-qr-attendance/demo/kiosk-simulator.html`
- Dashboard demo: `https://DL508.github.io/vc-qr-attendance/demo/dashboard-demo.html`

Now go back to the **About** panel (Step 6) and make sure the **Website** field
holds that landing-page URL.

> **Why this is safe to publish:** the demos are self-contained HTML that run in
> the visitor's browser with a *stand-in* for Veracross. No real credentials,
> student data, or school systems are involved — those live only in your private
> `.env` on your own server, which is never uploaded (it's git-ignored).

---

## 8. Create the versioned Releases (v1.0.0, v1.1.0, v1.1.1)

A **Release** is a downloadable, named version with notes. If you used Path A or
B, the tags already exist, so this is just adding notes. If you used Path C,
you'll create the tags here too.

Do this **three times**, once per version, newest last so the latest ends up on
top:

1. On your repo page, click **Releases** (right sidebar) → **Draft a new
   release** (or **Create a new release** the first time).
2. Click **Choose a tag**:
   - *Path A/B:* pick the existing tag — start with **`v1.0.0`**.
   - *Path C:* type **`v1.0.0`** and click **Create new tag: v1.0.0 on publish**.
3. **Release title:** `v1.0.0 — Initial open-source release`.
4. **Description:** open [`CHANGELOG.md`](CHANGELOG.md), copy the notes under the
   matching version heading, and paste them in. (Or click **Generate release
   notes** to auto-fill from history.)
5. For older versions (v1.0.0, v1.1.0): leave **Set as the latest release**
   **unchecked**. For the newest (**v1.1.1**): **check** *Set as the latest
   release*.
6. Click **Publish release**.

Repeat for:

| Tag | Suggested title | Latest? |
| --- | --- | --- |
| `v1.0.0` | v1.0.0 — Initial open-source release | no |
| `v1.1.0` | v1.1.0 — Dashboard, absentees, webhooks, manual check-in | no |
| `v1.1.1` | v1.1.1 — One-command Docker self-hosting | ✅ yes |

Visitors can now download any version from the **Releases** page, and the
newest is highlighted on your repo home page.

---

## 9. Confirm the automated tests (CI) are running

1. Click the **Actions** tab at the top of your repo.
2. You should see a workflow named **validate** running or finished. A green ✔
   means all the tests passed on GitHub's servers. (It runs automatically on
   every change — nothing to configure.)
3. *(Optional)* Add a status badge to the top of your README: Actions tab → click
   the **validate** workflow → **•••** menu → **Create status badge** → copy the
   markdown into `README.md`.

---

## 10. You're published — final checklist

- [ ] Repo is **public** and the files are all there
- [ ] **About** panel has a description, the Pages website URL, and topics
- [ ] **Live demo** opens at `https://DL508.github.io/vc-qr-attendance/`
- [ ] **Releases** page shows v1.0.0, v1.1.0, and v1.1.1 (v1.1.1 marked *Latest*)
- [ ] **Actions** tab shows a green ✔

Share the repo link and the demo link — anyone can now explore it, download a
version, or (if they're a Veracross school) deploy it from the README.

---

## 11. Publishing a future version (e.g. v1.2.0)

When you make changes later and want to cut a new version:

**Path A (GitHub Desktop):** make your edits → write a summary in the bottom-left
→ **Commit to main** → **Push origin**. Then create the tag on GitHub: Releases →
Draft a new release → **Choose a tag** → type `v1.2.0` → *Create new tag on
publish* → add notes → **Publish release**.

**Path B (command line):**
```bash
git add -A
git commit -m "feat: describe what changed"
git tag -a v1.2.0 -m "Version 1.2.0"
git push && git push origin --tags
```
Then add release notes on the Releases page as in Step 8.

Keep bumping the version sensibly: `v1.1.1 → v1.2.0` for new features,
`v1.1.1 → v1.1.2` for small fixes, `v1.x → v2.0.0` for big/breaking changes.

---

## 12. Troubleshooting

| Problem | Fix |
| --- | --- |
| GitHub Desktop says "not a Git repository" | You added the `-source` zip. Use the **`-git-repo`** zip instead. |
| Tags/releases tag list is empty | Push tags again: Desktop → *Repository → Push*; or `git push origin --tags`. |
| Demo link shows **404** | Pages needs 1–2 min to build; refresh. Check *Settings → Pages* shows **main / root**. Confirm the repo is **public**. |
| Demo loads but is blank | Open `…/demo/kiosk-simulator.html` directly; make sure the `demo/` folder uploaded. |
| Terminal asks for a password and rejects it | Use a **Personal Access Token** (Step in Path B), not your login password. |
| "Repository already exists" when publishing | You already created an empty repo with that name — in Desktop, use *Publish* to it, or rename one. |
| I don't want the website/demo | Skip Step 7, and remove the Website in the About panel. The repo and releases still work. |

---

## 13. A note on safety (please read)

This project is designed so **nothing sensitive is ever published**:

- Real Veracross credentials and device keys live only in a local `.env` file,
  which is **git-ignored** and never uploaded.
- Student data stays on your own server's local database, never in the repo.
- The public demos use a fake, in-browser stand-in for Veracross.

Before publishing, double-check you haven't added a real `.env` or any file with
student information. If `git status` (or GitHub Desktop's **Changes** list) ever
shows a `.env` file, **do not commit it** — it should stay on your machine only.
