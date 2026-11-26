Google Maps Lead Scraper

A Python-based Google Maps Business Lead Collection & Enrichment Tool with Desktop GUI and Chrome Extension Integration.

Collect business leads, scan company websites, discover Instagram and LinkedIn profile links, detect website chatbots, and identify publicly listed business decision-makers.

Built for lead generation professionals, sales teams, freelancers, and developers.

Features

- Google Maps Lead Collection: Receive business leads through a connected Chrome Extension.
- Website Enrichment: Scan business websites for useful information.
- Decision Maker Discovery: Find publicly listed founders, owners, CEOs, directors, and managers from business websites.
- Website Chatbot Detection: Check whether a business website has a chatbot.
- Social Profile Discovery: Find Instagram and LinkedIn profile links.
- Lead Filtering: Filter businesses by website, social profiles, and decision-maker availability.
- CSV Import: Import existing Google Maps lead CSV files.
- CSV Export: Export enriched business leads.
- Separate CSV Files: Generate separate LinkedIn and Instagram lead lists.
- Duplicate Detection: Avoid processing duplicate Google Maps Place IDs and shared websites.
- Desktop GUI: Easy-to-use Windows graphical interface.
- Live Extension Connection: Receive leads through a local connection on port 8765.

Lead Data Fields

Field| Description
Business Name| Name of the business
Website| Business website
Decision Maker| Publicly listed business decision-maker
Website Chatbot| Chatbot availability
Instagram| Instagram profile link
LinkedIn| LinkedIn profile link

Requirements

- Windows 10 or Windows 11
- Python 3.10 or newer
- Google Chrome (for the extension workflow)
- Internet connection

Installation

1. Download the Project

Clone the repository:

git clone https://github.com/zohansingh1999-droid/google-maps-lead-scraper.git

Or download the repository as a ZIP file and extract it.

2. Install Dependencies

Open the project folder and double-click:

install.bat

The installer automatically:

- Upgrades pip
- Installs Python dependencies
- Installs the Chromium browser
- Checks the required modules

3. Start the Application

Double-click:

start_gui.bat

Alternatively, run:

py gui.py

Manual Installation

If you prefer installing dependencies manually:

py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py -m playwright install chromium

How to Use

Method 1: Live Chrome Extension Connection

1. Start the desktop GUI.
2. Check that the extension connection is ON.
3. The local connection uses port "8765".
4. Open Google Maps in Chrome.
5. Connect a compatible Chrome Extension configured to use port "8765".
6. Start collecting business leads.
7. The GUI receives the collected business information.
8. Press Start to begin website enrichment.

Note: The Chrome Extension itself is not included in this repository yet. You need a compatible extension separately.

Method 2: CSV Import

1. Open the desktop application.
2. Select Browse / Upload CSV.
3. Import your existing Google Maps leads.
4. Configure your filters.
5. Press Start.
6. Export your enriched results.

Lead Filtering Options

The application supports:

- Skip leads without websites.
- Instagram OR LinkedIn required.
- Both Instagram AND LinkedIn required.
- Instagram required.
- LinkedIn required.
- No social profile filter.
- Skip leads without decision-makers.
- Manually remove selected leads.

Decision Maker Discovery

The tool searches publicly available business website content, including:

- Homepage
- About page
- Team page
- Leadership page
- Contact page
- Schema.org business information

It looks for publicly listed roles such as:

- Founder
- Owner
- CEO
- Director
- Manager

Important: LinkedIn and Instagram profile pages are not directly scraped. Decision-maker information may be unavailable for businesses that do not publish it.
File| Contents
"*_result.csv"| All enriched leads
"*_linkedin.csv"| Leads with LinkedIn profiles
"*_instagram.csv"| Leads with Instagram profiles

Command Line Usage

You can also run the enrichment engine without the GUI:

py enrich.py urls.csv --need-website --social any --need-owner --split --limit 5

Available social filter options:

- "any"
- "both"
- "instagram"
- "linkedin"
- "off"

Technology Stack

- Python
- Crawl4AI
- Playwright
- Chromium
- Tkinter
- HTTP Server
- CSV Processing

Project Structure

google-maps-lead-scraper/
│
├── gui.py
├── enrich.py
├── owner_finder.py
├── link_server.py
│
├── requirements.txt
├── install.bat
├── start_gui.bat
├── run.bat
│
└── README.md

Who Is This For?

- Lead Generation Agencies
- Freelancers
- Sales Development Representatives
- Business Development Professionals
- Developers
- B2B Prospecting Teams

Limitations

- Decision-maker discovery depends on publicly available website information.
- Social profile discovery does not guarantee that every profile will be found.
- Website scanning results depend on website accessibility.
- A compatible Chrome Extension is required for live Google Maps collection.
- The tool does not automatically send outreach messages.

Contributions

Contributions, bug reports, and feature suggestions are welcome.

Feel free to fork this repository and submit a pull request.

License

No license has been added yet. A license will be selected separately.

---

Built by Darshit Yadav

GitHub: https://github.com/zohansingh1999-droid

CSV Export

The application generates separate output files:
