# Text Analyzer

Offline-first text analysis for English and Arabic, with a simple browser-based interface.
Upload TXT, PDF, DOCX, XLSX, PPTX, and other supported text files for a detailed analysis.
Explore word and sentence counts, frequent terms, keywords, language, reading time, and sentiment.
Designed for students, teachers, researchers, writers, editors, and anyone reviewing documents privately on Windows.

## What this project does

Text Analyzer is a small web application that runs on your own Windows computer and opens in your browser. It reads pasted text or an uploaded document, extracts readable text where supported, and presents useful summaries. After installation, the application works offline; uploaded text is processed locally by the application and is not sent to an external analysis service.

### Main benefits

- **Understand long documents faster:** see word, character, sentence, and paragraph counts, estimated reading time, frequent words, repeated word pairs, keywords, and key phrases.
- **Work in English and Arabic:** language detection and sentiment features support both languages; text files can also be decoded from common Windows Arabic encodings.
- **Analyze common documents:** supports plain-text formats, PDF, and modern Microsoft Office Open XML files.
- **Keep documents on your own computer:** the local app does not require an online account or cloud analysis service.
- **Use a straightforward interface:** start the local server, open the page in a browser, then paste text or select a file.

### Who may find it useful?

Students reviewing assignments and research; teachers preparing or checking learning materials; writers and editors checking drafts; researchers scanning text-heavy documents; office users reviewing reports and spreadsheets; and anyone who wants a quick, private overview of a document. It is a text-analysis aid, not a substitute for professional translation, proofreading, legal review, or a full security scanner.

## Windows installation guide for beginners

These instructions are for **Windows 10 or Windows 11**. You do not need to know Python beforehand. Allow about 5–15 minutes for the first installation, depending on your internet connection. Internet access is needed once to download Python and install the required packages; after setup, the application can run offline.

### Step 1 — Download Python

1. Open the official Python downloads page: <https://www.python.org/downloads/windows/>.
2. Download a current 64-bit Python 3 release. This project requires Python **3.9 or newer**; a current supported release is recommended.
3. Run the installer you downloaded.
4. On the first installer screen, tick **Add python.exe to PATH** (or **Add Python to environment variables**) before choosing **Install Now**.
5. Wait for the installer to finish. If Windows asks for permission, approve the Python installer you intentionally downloaded from python.org.
6. Close and reopen any Command Prompt or PowerShell windows that were already open.

**Check Python:** open the Windows Start menu, type `Command Prompt`, open it, and enter:

```bat
py --version
```

You should see `Python 3.9` or a newer version. If `py` is not recognized, try `python --version`. If neither command works, rerun the Python installer and ensure the PATH option is enabled.

### Step 2 — Download this project

1. On this GitHub project page, select the green **Code** button.
2. Choose **Download ZIP** and wait for the download to finish.
3. Open File Explorer and go to **Downloads**.
4. Right-click the downloaded project ZIP and choose **Extract All...**.
5. Choose a convenient location, such as `Documents`, and select **Extract**.
6. Open the extracted `text-analyzer` folder. You should see files such as `setup.bat`, `run.bat`, `requirements.txt`, and the `app` and `tests` folders.

Do not run the app from inside the ZIP preview. Extract it first. Keep the project in a folder where your Windows account can create files; avoid protected Windows system folders.

### Step 3 — Install the application

1. In the extracted project folder, double-click **`setup.bat`**.
2. A black Command Prompt window opens. The setup script creates a separate Python environment in the project folder and installs the app's dependencies. Keep the window open while it works.
3. The first installation needs an internet connection and may take several minutes.
4. When setup reports that it finished, press a key if prompted. A `.venv` folder should now exist inside the project folder.

If Windows shows a SmartScreen warning, only continue if you intentionally downloaded this repository from its GitHub page and trust its source. The batch files are readable text files that you can inspect before running. Do not run files from a source you do not trust.

### Step 4 — Start the app

1. Double-click **`run.bat`** in the same project folder.
2. A Command Prompt window stays open while the app is running. Your default browser should open automatically to `http://127.0.0.1:8000`.
3. If the browser did not open, copy the local address printed in the black window and paste it into your browser. The port may be different if 8000 is already in use.
4. Keep the Command Prompt window open while using the app. Closing it stops the local server.
5. To stop the app, click the Command Prompt window and press **Ctrl+C**. Confirm if Windows asks whether to terminate the process.

The address `127.0.0.1` means the app is running on your own computer. Do not change the host to a public address or expose the server to the internet without appropriate security controls.

### Step 5 — Analyze text or a document

1. Open the Text Analyzer page in your browser.
2. Either paste or type text into the text box, or choose the file-upload control and select a document from your computer.
3. For an uploaded document, wait for extraction and analysis to finish. Large files take longer; dense spreadsheets can take noticeably longer than Word documents.
4. Review the counts, language, frequent words and phrases, keywords, reading-time estimate, and sentiment shown by the app.
5. To analyze a different document, replace the text or select another file and run the analysis again.
6. Your browser communicates with the local app on your computer. The app does not send document contents to a cloud text-analysis service.

### Supported files and important limits

Supported text extensions include `txt`, `md`, `csv`, `log`, `text`, `json`, and `srt`. Supported document formats include PDF and modern Office Open XML: `docx`, `xlsx`, and `pptx`. Maximum uploaded file size is **7 MiB**. PDFs are limited to 1,000 pages; visible spreadsheets to 500,000 non-empty cells. Extracted file text is capped at 10,000,000 characters.

Password-protected PDFs and legacy binary Office formats (`.doc`, `.xls`, `.ppt`) are not supported. A scanned PDF that contains page images rather than selectable text needs OCR; this app does not currently provide OCR. Some complex document layouts, diagrams, images, or embedded media may not be represented in extracted text. Review important extracted content against the original document.

## Troubleshooting

- **`py` or `python` is not recognized:** install Python from the official link above, select the PATH option, then close and reopen Command Prompt.
- **Setup says Python 3.9+ is required:** check `py --version`; install a newer Python version if necessary.
- **Dependency installation fails:** check your internet connection and retry `setup.bat`. If it still fails, open Command Prompt in the project folder and follow the manual commands below to see the full error.
- **The browser cannot connect:** make sure the black Command Prompt window is still open and says the server is running. Use the exact local URL printed there.
- **Port 8000 is busy:** `run.py` tries nearby ports automatically; use the URL it prints. Or run `run.bat --port 9000` to start from port 9000.
- **A document is rejected:** verify the file extension and size, ensure it is not password-protected, and make sure it is a supported modern format. For a scanned PDF, OCR the document with a trusted tool first, then analyze a text-searchable PDF.
- **Windows says a file is blocked:** only use files downloaded from a source you trust. Review the batch file contents; do not disable Windows security protections globally.
- **Need a clean reinstall:** close the running app, delete the `.venv` folder inside the project directory, then double-click `setup.bat` again. This removes only the project's virtual environment; do not delete your source documents.

## Optional: use Command Prompt commands instead of double-clicking

Open Command Prompt, then change directory to the extracted project folder. For example, if it is in Documents:

```bat
cd /d "%USERPROFILE%\Documents\text-analyzer"
setup.bat
run.bat
```

The setup script installs development dependencies too, which are needed for running tests. If you only want to run the app and prefer a minimal install, use these commands instead:

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

Leave that window open while using the app. Press **Ctrl+C** to stop it. Optional run settings include:

```bat
.venv\Scripts\python.exe run.py --port 9000
.venv\Scripts\python.exe run.py --no-browser
```

## Optional: run the tests

Tests are for checking the project, not required for ordinary use. Open Command Prompt in the project folder, then run:

```bat
.venv\Scripts\python.exe -m pytest -q
```

The suite should finish with a summary similar to `59 passed`. To run only the 200-page file-upload tests:

```bat
.venv\Scripts\python.exe -m pytest -q tests\test_large_documents.py
```

To recreate the 200-page PDF, 200-page DOCX, and dense 200-sheet XLSX test samples, install development dependencies (already installed by `setup.bat`) and run:

```bat
.venv\Scripts\python.exe tests\generate_stress_fixtures.py
.venv\Scripts\python.exe -m pytest -q tests\test_large_documents.py
```

## What the results mean

- **Word count:** number of detected words in the supplied text.
- **Sentence count:** estimated number of sentences based on punctuation and language-aware rules.
- **Paragraph count:** number of separated text blocks.
- **Character count:** number of characters, with and without spaces as shown by the interface.
- **Reading time:** an estimate, not a promise of the time a particular person will need.
- **Frequent words:** words that appear most often; common stop words can be excluded or included where the option is available.
- **Word pairs / bigrams:** pairs of adjacent words that repeat in the text.
- **Keywords and key phrases:** terms selected as useful summaries of the document; they are suggestions, not a machine-generated abstract.
- **Language detection:** an automatic estimate of the text's language; short or mixed-language text may be harder to classify.
- **Sentiment:** a rough positive/negative/neutral estimate from language patterns, not an assessment of truth, intent, quality, or a person's character.
- **Text extraction:** conversion of readable document content into text before analysis; page layout and visual formatting are not preserved.

## Project details

- **Application type:** local web application for Windows desktop use.
- **Languages analyzed:** English and Arabic.
- **Interface language:** English.
- **Network use:** internet is required for first-time package installation; the running app is designed to work locally and offline afterward.
- **Technologies:** Python, FastAPI, NLTK, VADER Sentiment, langdetect, stopwordsiso, pypdf, python-docx, openpyxl, python-pptx, HTML, CSS, and JavaScript.
- **Limits:** file and request limits help control resource use, but do not replace antivirus scanning or a professional security review. Do not expose the development server directly to the public internet.
- **Automated test note:** the test suite exercises the API and document extraction; it does not currently include full browser-based Playwright end-to-end tests.

## API reference

When the app is running locally, interactive API documentation is available at `http://127.0.0.1:8000/docs` (use the port printed by `run.py`). Main endpoints:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Check whether the local app is responding. |
| `POST` | `/api/analyze` | Analyze JSON text and analysis options. |
| `POST` | `/api/analyze/file` | Upload and analyze a supported document. |

## Repository structure

```text
app/analyzer.py        Analysis logic
app/arabic_lexicon.py  Arabic sentiment words
app/textio.py          Text decoding and document extraction
app/main.py            FastAPI application and API endpoints
app/static/            Browser interface (HTML, CSS, JavaScript)
tests/                 Automated tests
test_fixtures/         200-page / dense-workbook sample files
test_results/          Test reports
setup.bat              First-time Windows setup
run.bat                Windows app launcher
test.bat               Windows test runner
run.py                 Python server launcher
requirements.txt        Runtime dependencies
requirements-dev.txt    Development and test dependencies
```

## License

No license file is currently included. Unless a license is added, all rights remain with the copyright holder; do not assume the code is licensed for reuse, redistribution, or modification. Add a suitable open-source license if you intend to grant those permissions.