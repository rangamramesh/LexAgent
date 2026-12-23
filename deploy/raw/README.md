# Regulation texts used to build the image

`ai_act.txt`, `gdpr.txt` and `dsa.txt` are the official texts of Regulation (EU) 2024/1689, 2016/679 and
2022/2065, downloaded from EUR-Lex / the Publications Office (CELLAR) by the `bundle-texts` workflow and
converted to plain text. Source: © European Union, https://eur-lex.europa.eu. Reuse is authorised under
Commission Decision 2011/833/EU. When these files are present, the image build doesn't download anything
from EU servers.

## Manual fallback

The Lambda image downloads the AI Act, GDPR and DSA from EUR-Lex while it builds.
If EUR-Lex blocks that automated request, open each link in a browser, save the page
as HTML into this folder with the file name below, commit, and rebuild:

| File | Regulation |
|---|---|
| `ai_act.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689 |
| `gdpr.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32016R0679 |
| `dsa.html` | https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2065 |
