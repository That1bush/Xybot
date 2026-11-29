# Xybot

A self-hosted Discord bot template marketplace and developer community.

## Included in this starter version

- Public template browsing and search
- Account registration and login
- ZIP downloads require an account
- Template uploads require an account
- **Every template must include copyable source code**
- Optional ZIP attachment
- Staff review queue: pending, approved, rejected, changes requested
- Creator dashboard and public profiles
- Staff-assigned profile badges
- Community forum with categories, posts and replies
- Template favourites and reviews
- SQLite database; files stored locally

## Requirements

- Windows 10/11
- Python 3.10 or newer
- Internet connection for the first dependency installation

## Start on Windows

1. Extract the `Xybot` folder.
2. Put your brand images in `static/images/`:
   - `logo.png` — website logo shown in the navigation/header.
   - `logo2.png` — browser tab icon (favicon).
3. Double-click `run_windows.bat`.
4. Open http://127.0.0.1:5000.

The first run creates a virtual environment, installs requirements and creates the SQLite database.

## Create the owner account

1. Stop the website with Ctrl+C.
2. Open a terminal in the Xybot folder.
3. Run:

   ```powershell
   .venv\Scripts\activate
   py create_owner.py
   ```

4. Enter your owner username, email and password.
5. Start Xybot again with `run_windows.bat`.

The owner account has the Owner, Staff and Developer badges and can access `/staff`.

## Logo files

The application expects these exact paths:

- `static/images/logo.png`
- `static/images/logo2.png`

If the files are missing, the site displays a text logo and uses a simple fallback favicon.

## Local network access

By default, Xybot only listens on your own computer.

To allow other devices on your home network to access it, open PowerShell in the project folder and run:

```powershell
$env:HOST="0.0.0.0"
py app.py
```

Find your computer's local IPv4 address with `ipconfig`, then visit:

`http://YOUR-LOCAL-IP:5000`

Only do this on a trusted private network. Do not port-forward this development server to the public internet.

## Before putting Xybot on the public internet

This project is an early working foundation, not a production-hardened public service. Before public hosting:

- Set a long random `XYBOT_SECRET_KEY` environment variable.
- Use HTTPS and set `COOKIE_SECURE=1`.
- Run behind a production WSGI server and reverse proxy; do not expose Flask's development server.
- Add CSRF protection to all forms.
- Add email verification, password reset, login rate limits and account recovery.
- Add malware scanning and a proper quarantine/review process for uploaded ZIPs and source files.
- Add backups for `instance/xybot.sqlite3` and `instance/uploads/`.
- Configure upload limits and moderation staffing.
- Review the code and dependencies for security.

## Important upload safety notes

- ZIP files are stored without being extracted by the server.
- ZIP paths are checked for common traversal patterns and archive size limits.
- Uploads remain pending until staff review.
- Staff approval is not a guarantee that code is safe. Users should inspect code before running it.
- Never upload Discord bot tokens, passwords, API keys or private credentials.
- The code viewer displays user-submitted source as escaped text, not executable HTML.

## Main folders

- `app.py` — Flask routes, database and application logic
- `templates/` — HTML pages
- `static/css/` — styles
- `static/js/` — browser-side interactions
- `static/images/` — logo.png and logo2.png
- `instance/` — database and uploaded ZIPs
