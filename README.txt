MAPS LEADS SCRAPER - GUI + live link to the Chrome extension
=======================================================================
SETUP (one time)
  Double-click install.bat. It installs the scraping engine, all its modules and the Chromium browser,
  then checks that everything works. (Needs Python 3.10+ and an internet connection.)
  Manual way: py -m pip install -U -r requirements.txt   then   py -m playwright install chromium

WINDOW LAYOUT
  - Top bar (always visible): Start, Stop, Remove selected, Save table as, Open folder, Hide/Show settings, progress bar.
  - Middle: Settings area. It scrolls (mouse wheel or the scrollbar on its right).
  - Bottom: big Results table (scroll right to see LinkedIn, chatbot etc.) and the Log.
  - Drag the divider between Settings and Results to make the table taller, or press "Hide settings".
  - The window starts maximised on Windows.

RUN
  Double-click start_gui.bat, or in a terminal / VS Code:  py gui.py
  The top of the window shows "Extension link ON -> port 8765".
  Use the same port in the extension ("Scraper GUI port").

TWO WAYS TO USE IT
  A) Live (extension + GUI connected): open the GUI, then press Start in the extension on Google Maps.
  B) From a file: Browse / Upload a CSV (or paste URLs) and press Start.

COLUMNS
  Business name, Website, Decision maker, Website chatbot, Instagram, LinkedIn

DECISION MAKER (owner / founder / CEO / director / manager ...)
  Found on the business website only: Home plus the About / Team / Leadership / Contact pages
  ("Extra pages" setting), the page text and the schema.org data.
  Example: "Ravi Sharma (Founder, CEO); Anita Rao (Operations Manager)"
  If no name is written on the site but it links to a personal LinkedIn profile, the name is guessed from
  that link and marked "(LinkedIn profile linked on site)".
  LinkedIn and Instagram profiles themselves are NOT scraped (login wall / blocking / their terms).
  Many small businesses do not name an owner on their site, so this column will often be empty.

FILTERS (which leads are kept)
  - Skip leads that have no website
  - Instagram / LinkedIn filter (choose one):
      Either one is enough  - keep the lead if Instagram OR LinkedIn is found (default)
      Both required         - Instagram AND LinkedIn
      Instagram required / LinkedIn required
      No filter             - keep leads even without Instagram / LinkedIn
  - Skip leads where no owner / decision maker is found
  - Select leads in the table and press "Remove selected" (or Delete). Result files update instantly.

SEPARATE FILES (one scrape, several outputs)
  <name>_result.csv     all leads
  <name>_linkedin.csv   only leads with LinkedIn  (Business name, Website, Decision maker, Website chatbot, LinkedIn)
  <name>_instagram.csv  only leads with Instagram (Business name, Website, Decision maker, Website chatbot, Instagram)

DUPLICATES
  The same business (Maps place ID) is never processed twice, and leads that share a website are removed.

TERMINAL USAGE (no GUI)
  py enrich.py urls.csv --need-website --social any --need-owner --split --limit 5
  (--social any | both | instagram | linkedin | off)
