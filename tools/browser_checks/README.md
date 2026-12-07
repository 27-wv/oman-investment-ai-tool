# Real-browser checks

Playwright scripts that drive the app in Chrome the way a user does: type values in
several sections, type into a table cell last and click Run Assessment at once,
switch views, add and delete table rows, and download the PDF and Excel files.

    streamlit run app.py --server.port 8599          # in one terminal
    python tools/browser_checks/ammonia_expected.py  # expected values from the engine
    python tools/browser_checks/t_case1.py
    python tools/browser_checks/t_case2.py
    python tools/browser_checks/t_new.py             # ammonia test case + 4 switch combinations
    python tools/browser_checks/t_pills.py           # project artwork, information card, rounded section buttons

Set APP_URL to check another address. Screenshots and downloads go to /tmp/chk/pw.
Chrome is expected at /usr/bin/google-chrome (change `executable_path` if needed).
