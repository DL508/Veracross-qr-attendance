> **New to GitHub?** Follow the full, click-by-click [`PUBLISHING_GUIDE.md`](PUBLISHING_GUIDE.md)
> instead — it covers accounts, uploading, the live demo, the About panel, and releases.

# Pushing this to GitHub

This folder is already a git repository with one clean commit on `main`.

## 1. Already personalized ✅
This repo is already stamped for **David Lee (github.com/DL508)** — the MIT
license, README, and clone URLs all use your details. Nothing to do here.
(To re-stamp later: `./personalize.sh "New Name" "newhandle"`.)

## 2. Create an empty repo on GitHub
On github.com → **New repository** → name it `vc-qr-attendance`
(or anything). Do **not** add a README/license/.gitignore there — this repo
already has them.

## 3. Add the remote and push
```bash
git remote add origin https://github.com/DL508/vc-qr-attendance.git
git branch -M main
git push -u origin main
```

## 4. Fill in the GitHub "About" panel
Open the repo → click the ⚙️ next to **About** and paste the description and
topics from [`docs/ABOUT.md`](docs/ABOUT.md).

## 5. (Optional) confirm CI
The included GitHub Actions workflow (`.github/workflows/ci.yml`) runs both
validation suites on push. Check the **Actions** tab after your first push.

---

If you were given the **plain zip** instead of the git folder, unzip it, then:
```bash
cd vc-qr-attendance
git init && git add -A && git commit -m "feat: VC QR Attendance v1.0.0"
```
and continue from step 2 above.
