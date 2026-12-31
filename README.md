# 365 Savings Pot (Streamlit)

Save ₹10 to ₹3,650 across 365 days, in any order. Pick an open amount, transfer it, cross it off. The full year adds up to ₹6,67,950.

- Visitors get a demo with sample data that resets on reload.
- The owner enters a passcode to unlock the live data, stored in a private Google Sheet.

Built with Python and Streamlit. A small Google Apps Script JSON API sits in front of the Sheet.

## Run locally

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run streamlit_app.py
```

## Deploy

1. Push this folder to a GitHub repository.
2. On [share.streamlit.io](https://share.streamlit.io), create an app from that repository with `streamlit_app.py` as the main file.
3. To connect the live Sheet, open the app's **Settings > Secrets** and add the two values shown in `.streamlit/secrets.toml.example`. Use a long random passcode. Without both values the app stays in demo mode.

Never commit the Apps Script URL. Anyone who has it can read and change the Sheet.

## Install as an app

- **Windows (Chrome):** menu > Cast, save and share > Install page as app.
- **Windows (Edge):** menu > More tools > Apps > Install this site as an app.
- **Android (Chrome):** menu > Add to Home screen.
- **iPhone (Safari):** Share > Add to Home Screen.

Streamlit Community Cloud puts an app to sleep after 12 hours without visits. The first visit after that shows a wake-up button.

## Test

```powershell
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```
