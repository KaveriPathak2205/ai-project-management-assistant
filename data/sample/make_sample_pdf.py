"""Creates a fictional two-page project status report as a PDF."""
from pathlib import Path

import pymupdf

PAGE_1 = """Weekly Status Report - Demo Substation Project
Status date: 30 November 2026

Summary
The project is progressing, but several activities need attention this week.

Progress this week

Foundation design (owner: Mona) was planned to finish on 20 November 2026. The team now forecasts completion on 27 November 2026. Progress is 85 percent.

Equipment procurement is a project milestone owned by Omar. It is planned for 18 December 2026, but the supplier has confirmed a delay, so delivery is now forecast for 8 January 2027. Progress is 50 percent.

Cable routing drawings (owner: Layla) are planned for 9 December 2026 and are 40 percent complete.
"""

PAGE_2 = """Weekly Status Report - Demo Substation Project (page 2)

Site access approval is a milestone owned by Sara. It is planned for 11 December 2026 and is 75 percent complete. It is blocked because the permit is still pending with the authority.

Transformer delivery (owner: Omar) is planned for 5 January 2027. Port congestion may delay the shipment. No progress figure has been reported.

Commissioning plan (owner: Mona) is planned for 15 February 2027 and is 10 percent complete.

Next week
The weekly project meeting takes place on Monday 7 December 2026.
"""

out = Path(__file__).parent / "sample_report.pdf"
doc = pymupdf.open()
for text in (PAGE_1, PAGE_2):
    page = doc.new_page()
    left_over = page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11, fontname="helv")
    assert left_over >= 0, "text did not fit on the page"
doc.save(out)
print("Created", out)