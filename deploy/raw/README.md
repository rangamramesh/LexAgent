# Manual fallback for the regulation texts

The Lambda image downloads the AI Act, GDPR and DSA from EUR-Lex while it builds.
If EUR-Lex blocks that automated request, open each link in a browser, save the page
as HTML into this folder with the file name below, commit, and rebuild:

| File | Regulation |
|---|---|
| `ai_act.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689 |
| `gdpr.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32016R0679 |
| `dsa.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2065 |
