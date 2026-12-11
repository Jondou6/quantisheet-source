"""Made-up spec books for the bid-facts tests (Dec 11). No real book is
in the repo, so each of these is written in the wording of a kind of
front end the real ones use, with the traps the real ones set:

  aia_book()      AIA / MasterSpec front end; the days are a blank the
                  bidder fills, the damages and insurance are "in the
                  Agreement" / A201, which are not bound in; the bid
                  security is kept "as liquidated damages"; bids stay
                  open 60 days; a scanned geotechnical report at the back
  ejcdc_book()    EJCDC C-520 Agreement and C-800: 370 / 400 days, $1,000
                  a day, "90 percent ... the balance being retainage",
                  a "Cash Allowances" clause that lists nothing, a
                  lump-sum bid with two deductive alternates
  hud_book()      a federally funded job: 180 consecutive calendar days
                  on the bid form, $500 a day, the wage act's $10 a day,
                  the days to sign after the Notice of Award, a
                  preconstruction conference (not a pre-bid), a
                  unit-price bid schedule with four additive alternates
  template_book() a front end whose template wasn't fully edited: "within
                  170 days", "$200 for each day" after a list marker,
                  "until November 12, 2026 at 2:00 p.m.", "95 percent
                  ... (with the balance being retainage)", and a pre-bid
                  that "will not be held" and is "mandatory"

Each returns a fitz document; PAGES_OF names the 1-based page each
answer is on.
"""
import textwrap

import fitz


class _Maker:
    def __init__(self):
        self.d = fitz.open()

    def page(self, lines, start=72, size=10, x=72):
        p = self.d.new_page(width=612, height=792)
        y = start
        for ln in lines:
            if isinstance(ln, tuple):
                for xx, t in ln:
                    p.insert_text((xx, y), t, fontsize=size)
                y += size + 4
                continue
            for part in (textwrap.wrap(ln, 92) or [""]):
                p.insert_text((x, y), part, fontsize=size)
                y += size + 4
        return self.d.page_count          # the 1-based page just made

    def scan(self, n=1):
        pm = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 50, 50), 0)
        pm.clear_with(200)
        for _ in range(n):
            p = self.d.new_page(width=612, height=792)
            p.insert_image(fitz.Rect(72, 72, 500, 700), pixmap=pm)
        return self.d.page_count

    def section(self, number, title, body):
        return self.page([f"SECTION {number} - {title}"] + body +
                         ["", f"END OF SECTION {number}"])

    def doc(self, title, body, foot=None):
        return self.page([title] + body + ["", foot or title], start=110)


_CONCRETE = ["PART 3 - EXECUTION", "3.4 CURING",
             "A. Cure concrete for not less than 7 days. Do not load slabs "
             "until the concrete has reached its 28 days strength.",
             "B. Complete the Work of this Section within 14 days of form "
             "removal."]


def aia_book(scans=4):
    m, at = _Maker(), {}
    m.page(["PROJECT MANUAL", "COUNTY ANIMAL SHELTER", "Volume 1"], 300, 20)
    rows = [((72, n), (150, t + " " + "." * 12), (520, "1")) for n, t in (
        ("00 21 13", "INSTRUCTIONS TO BIDDERS"), ("00 41 13", "BID FORM"),
        ("00 73 00", "SUPPLEMENTARY CONDITIONS"), ("01 21 00", "ALLOWANCES"),
        ("01 23 00", "ALTERNATES"), ("02 10 00", "GEOTECHNICAL REPORT"),
        ("03 30 00", "CAST-IN-PLACE CONCRETE"))]
    m.page(["TABLE OF CONTENTS",
            "DIVISION 00 - PROCUREMENT AND CONTRACTING REQUIREMENTS"] + rows)
    at["bid_bond"] = m.section("00 21 13", "INSTRUCTIONS TO BIDDERS", [
        "1.1 BID SECURITY",
        "A. Each Bid shall be accompanied by a bid security in the form of a "
        "bid bond in the amount of five percent (5%) of the Base Bid.",
        "B. If the successful Bidder fails to execute the Contract within 10 "
        "days after the Notice of Award, the bid security shall be forfeited "
        "to the Owner as liquidated damages, not as a penalty.",
        "1.2 Time for receipt of bids will be as stated in the County's "
        "Invitation to Bid.",
        "1.3 Bids shall remain open and may not be withdrawn for a period of "
        "60 days after the bid opening.",
        "1.4 Liquidated damages will be assessed as stated in the Agreement."])
    at["contract_time"] = m.section("00 41 13", "BID FORM", [
        "1.1 BID INFORMATION", "A. Bidder: ____________________",
        "1.2 BASE BID: $____________________",
        "1.3 TIME OF COMPLETION",
        "A. The undersigned Bidder proposes and agrees to substantially "
        "complete the Work within ______________ calendar days (Bidder to "
        "insert) from the date of the Notice to Proceed.",
        "1.4 ALTERNATES",
        "A. Alternate No. 1: 70 kW solar photovoltaic system (Section 48 14 "
        "00). ADD $__________",
        "Signature: ______________"])
    at["alternates"] = at["contract_time"]
    at["insurance"] = m.section("00 73 00", "SUPPLEMENTARY CONDITIONS", [
        "1.1 INSURANCE",
        "A. The Contractor shall purchase and maintain insurance as required "
        "by AIA Document A201, General Conditions of the Contract for "
        "Construction.",
        "1.2 Liquidated damages, if any, are as set forth in the Agreement."])
    at["allowances"] = m.section("01 21 00", "ALLOWANCES", [
        "PART 3 - EXECUTION", "3.3 SCHEDULE OF ALLOWANCES",
        "A. Allowance No. 1: Lump-Sum Allowance: Include the sum of $1,500 "
        "for the building plaque.",
        "B. Allowance No. 2: Lump-Sum Allowance: Include the sum of $5,000 "
        "for the ornamental metal emblem.",
        "C. Allowance No. 3: Lump-Sum Allowance: Include the sum of $7,500 "
        "for the primary identification sign."])
    m.section("01 23 00", "ALTERNATES", [
        "PART 3 - EXECUTION", "3.1 SCHEDULE OF ALTERNATES",
        "A. Alternate No. 1: 70 kW solar photovoltaic system as specified in "
        "Section 48 14 00."])
    at["scan_from"] = m.d.page_count + 1
    at["scan_to"] = m.scan(scans)         # 02 10 00, bound in as pictures
    m.section("03 30 00", "CAST-IN-PLACE CONCRETE", _CONCRETE + [
        "C. Unit prices for additional concrete are not part of this "
        "Contract. Retain samples for the testing agency."])
    return m.d, at


def ejcdc_book():
    m, at = _Maker(), {}
    m.page(["CONTRACT DOCUMENTS AND SPECIFICATIONS",
            "WASTEWATER TREATMENT FACILITY IMPROVEMENTS"], 300, 18)
    at["bid_date"] = m.doc("ADVERTISEMENT FOR BIDS", [
        "Sealed Bids for the construction of the Wastewater Treatment "
        "Facility Improvements will be received by the Town of Marlow, at "
        "the Marlow Town Hall, 5983 Lartigue Street, Marlow, SC 29817, until "
        "2:00 PM local time on March 12, 2025, at which time the Bids "
        "received will be publicly opened and read.",
        "A pre-bid conference will be held at 2:00 PM local time on February "
        "27, 2025 at the Marlow Town Hall. Attendance at the pre-bid "
        "conference is highly encouraged but is not mandatory.",
        "Bid security shall be furnished in accordance with the Instructions "
        "to Bidders."])
    at["prebid"] = at["bid_date"]
    at["bid_bond"] = m.doc("INSTRUCTIONS TO BIDDERS", [
        "ARTICLE 8 - BID SECURITY",
        "8.01 A Bid must be accompanied by Bid security made payable to "
        "Owner in an amount of 5 percent of Bidder's maximum Bid price and in "
        "the form of a certified check, bank money order, or a Bid bond.",
        "8.02 The Bid security of the apparent Successful Bidder will be "
        "retained until Owner awards the contract; if the Successful Bidder "
        "fails to execute and deliver the Agreement within 15 days after the "
        "Notice of Award, Owner may annul the Notice of Award and the Bid "
        "security of that Bidder will be forfeited.",
        "ARTICLE 12 - All Bids will remain subject to acceptance for 60 days "
        "after the Bid opening."])
    at["alternates"] = m.doc("BID FORM", [
        "ARTICLE 5 - BASIS OF BID",
        "5.01 Bidder will complete the Work in accordance with the Contract "
        "Documents for the following price:",
        "Lump Sum Bid Price $____________________",
        "Deductive Alternate No. 1: Delete the standby generator. DEDUCT "
        "$__________",
        "Deductive Alternate No. 2: Delete the administration building "
        "canopy. DEDUCT $__________",
        "ARTICLE 6 - TIME OF COMPLETION",
        "6.01 Bidder agrees that the Work will be substantially complete and "
        "will be completed and ready for final payment on or before the "
        "dates or within the number of calendar days indicated in the "
        "Agreement."])
    at["unit_prices"] = at["alternates"]
    at["contract_time"] = m.doc("AGREEMENT", [
        "ARTICLE 4 - CONTRACT TIMES",
        "4.02 Contract Times: Days",
        "A. The Work will be substantially completed within 370 days after "
        "the date when the Contract Times commence to run as provided in "
        "Paragraph 4.01 of the General Conditions, and completed and ready "
        "for final payment in accordance with Paragraph 15.06 of the General "
        "Conditions within 400 days after the date when the Contract Times "
        "commence to run.",
        "4.03 Liquidated Damages",
        "A. Contractor and Owner recognize that time is of the essence and "
        "that Owner will suffer financial and other losses if the Work is "
        "not completed within the times specified above.",
        "1. Substantial Completion: Contractor shall pay Owner $1,000 for "
        "each day that expires after the time (as duly adjusted pursuant to "
        "the Contract) specified in Paragraph 4.02.A above for Substantial "
        "Completion until the Work is substantially complete."])
    at["ld"] = at["contract_time"]
    at["retainage"] = m.doc("AGREEMENT", [
        "ARTICLE 6 - PAYMENT PROCEDURES",
        "6.02 Progress Payments; Retainage",
        "1. Prior to Substantial Completion, progress payments will be made "
        "in an amount equal to the percentage indicated below but, in each "
        "case, less the aggregate of payments previously made:",
        "a. 90 percent of Work completed (with the balance being retainage). "
        "If the Work has been 50 percent completed as determined by "
        "Engineer, and if the character and progress of the Work have been "
        "satisfactory to Owner and Engineer, there will be no additional "
        "retainage; and",
        "b. 90 percent of cost of materials and equipment not incorporated "
        "in the Work (with the balance being retainage).",
        "B. Upon Substantial Completion, Owner shall pay an amount "
        "sufficient to increase total payments to Contractor to 98 percent "
        "of the Work completed, less such amounts set off by Owner."])
    m.doc("GENERAL CONDITIONS", [
        "ARTICLE 13 - COST OF THE WORK; ALLOWANCES; UNIT PRICE WORK",
        "13.02 Allowances",
        "A. It is understood that Contractor has included in the Contract "
        "Price all allowances so named in the Contract Documents.",
        "B. Cash Allowances: Contractor agrees that the cash allowances "
        "include the cost to Contractor of materials and equipment.",
        "13.03 Unit Price Work",
        "A. Where the Contract Documents provide that all or part of the "
        "Work is to be Unit Price Work, initially the Contract Price will be "
        "deemed to include for all Unit Price Work an amount equal to the "
        "sum of the unit price for each separately identified item."])
    at["builders_risk"] = m.doc("GENERAL CONDITIONS", [
        "ARTICLE 6 - BONDS AND INSURANCE",
        "6.05 Property Insurance",
        "A. Builder's Risk: Unless otherwise provided in the Supplementary "
        "Conditions, Contractor shall purchase and maintain builder's risk "
        "insurance upon the Work on a completed value basis."])
    at["insurance"] = m.doc("SUPPLEMENTARY CONDITIONS", [
        "SC-6.03 Contractor's Liability Insurance",
        "The limits of liability for the insurance required by Paragraph "
        "6.03 of the General Conditions shall provide coverage for not less "
        "than the following amounts:",
        "1. Commercial General Liability: Each Occurrence $500,000; General "
        "Aggregate $1,000,000.",
        "2. Owner's and Contractor's Protective Liability: Each Occurrence "
        "$500,000; Aggregate $1,000,000.",
        "3. Automobile Liability: Combined Single Limit $500,000."])
    m.section("03 30 00", "CAST-IN-PLACE CONCRETE", _CONCRETE)
    return m.d, at


def hud_book():
    m, at = _Maker(), {}
    m.page(["CONTRACT DOCUMENTS", "PUMP STATION REPLACEMENT"], 300, 18)
    at["bid_date"] = m.doc("ADVERTISEMENT FOR BIDS", [
        "Project Title: Pump Station Replacement",
        "Owner: City of Harlan, SC",
        "Engineer: Tidewater Engineering, Inc.",
        "Separate sealed bids for the City of Harlan, SC for the Pump "
        "Station Replacement will be received at City Hall at 401 West Main "
        "Street, Harlan, SC 29536 until 2:00 P.M. on December 17th, 2026, "
        "and then at said place be publicly opened and read aloud.",
        "The Information for Bidders, Bid Form, Bid Bond, Performance and "
        "Payment Bond, and other contract documents may be examined at the "
        "office of the Engineer.",
        "Bidders must comply with the Davis-Bacon Act and the Contract Work "
        "Hours and Safety Standards Act."])
    at["bid_bond"] = m.doc("INFORMATION FOR BIDDERS", [
        "Each bid must be accompanied by a bid bond payable to the Owner "
        "for five percent (5%) of the total amount of the bid.",
        "The party to whom the contract is awarded will be required to "
        "execute the Agreement within ten (10) calendar days from the date "
        "when Notice of Award is delivered to the bidder. In case of failure "
        "of the bidder to execute the Agreement, the Owner may consider the "
        "bidder in default, in which case the bid bond accompanying the "
        "proposal shall become the property of the Owner as liquidated "
        "damages.",
        "A preconstruction conference will be held within 20 days after the "
        "Notice of Award on January 12, 2027 at 10:00 A.M. Attendance is "
        "mandatory for the Contractor."])
    at["contract_time"] = m.doc("BID FORM", [
        "Bidder: ____________________",
        "The Bidder hereby agrees to commence work under this contract on or "
        "before a date to be specified in the written Notice to Proceed of "
        "the Owner and to fully complete the project within 180 consecutive "
        "calendar days thereafter. Bidder further agrees to pay as "
        "liquidated damages, the sum of $500.00 for each consecutive "
        "calendar day thereafter as provided in Section 15 of the General "
        "Conditions.",
        "Bidder agrees to perform all the work described in the contract "
        "documents for the following unit prices:"])
    at["ld"] = at["contract_time"]
    rows = []
    for i, (what, unit, qty) in enumerate((
            ("6-inch PVC force main", "LF", "626"),
            ("8-inch HDPE directional drill", "LF", "400"),
            ("Duplex pump station", "EA", "2"),
            ("24-inch Class III RCP", "LF", "24"),
            ("Erosion control", "LS", "1")), 1):
        rows.append(((72, f"{i}."), (100, what), (330, unit), (370, qty),
                     (420, "$________"), (500, "$________")))
    at["unit_prices"] = m.doc("BID FORM", [
        ((72, "ITEM"), (100, "DESCRIPTION"), (330, "UNIT"), (370, "QTY"),
         (420, "UNIT PRICE"), (500, "TOTAL"))] + rows + [
        "TOTAL BASE BID $____________________"])
    alts = []
    for i, what in enumerate(("Bypass pumping connection", "Odor control "
                              "unit", "Spare pump", "Site fencing"), 1):
        alts.append(((72, f"{i}."), (100, what), (330, "LS"), (370, "1"),
                     (420, "$________")))
    at["alternates"] = m.doc("BID FORM", ["ADDITIVE ALTERNATE BID ITEMS"] +
                             alts + ["TOTAL OF ALTERNATES $______________",
                                     "Respectfully submitted:"])
    m.doc("FEDERAL LABOR STANDARDS PROVISIONS", [
        "Contract Work Hours and Safety Standards Act. Violation; liability "
        "for unpaid wages; liquidated damages. The contractor shall be "
        "liable to the United States for liquidated damages. Such liquidated "
        "damages shall be computed with respect to each individual laborer "
        "or mechanic employed in violation of the clause, in the sum of $10 "
        "for each calendar day on which such individual was required or "
        "permitted to work in excess of the standard workweek of 40 hours."])
    at["retainage"] = m.doc("GENERAL CONDITIONS", [
        "19. PAYMENTS TO CONTRACTOR",
        "The Owner may retain up to ten percent (10%) of the amount of each "
        "progress payment until final completion and acceptance of all work "
        "covered by the contract."])
    at["insurance"] = m.doc("SUPPLEMENTAL GENERAL CONDITIONS", [
        "21. INSURANCE",
        "The Contractor shall purchase and maintain the following insurance:",
        "A. Commercial General Liability: $1,000,000 each occurrence; "
        "$2,000,000 general aggregate.",
        "B. Automobile Liability: $1,000,000 combined single limit.",
        "C. Excess Liability (Umbrella): $2,000,000 each occurrence.",
        "D. Employer's Liability: $500,000 each accident.",
        "E. Builder's Risk: The Contractor shall procure and maintain "
        "builder's risk insurance for the full insurable value of the "
        "project."])
    at["builders_risk"] = at["insurance"]
    m.section("03 30 00", "CAST-IN-PLACE CONCRETE", _CONCRETE)
    return m.d, at


def template_book():
    m, at = _Maker(), {}
    m.page(["PROJECT MANUAL", "MILL COURT STREETSCAPE"], 300, 18)
    at["bid_date"] = m.doc("ADVERTISEMENT FOR BIDS", [
        "The County of Edgemont is requesting Bids for the construction of "
        "the Mill Court Streetscape. Bids for the construction of the "
        "Project will be received at the County Administration Building "
        "located at 506 Bettis Academy Road, Graniteville, SC 29829, until "
        "November 12, 2026 at 2:00 p.m. local time. At that time the Bids "
        "received will be publicly opened and read."])
    at["prebid"] = m.doc("ADVERTISEMENT FOR BIDS", [
        "Pre-bid Conference",
        "A pre-bid conference for the Project will not be held. Attendance "
        "at the pre-bid conference is mandatory."])
    at["bid_bond"] = m.doc("INSTRUCTIONS TO BIDDERS", [
        "ARTICLE 8 - BID SECURITY",
        "8.01 A Bid must be accompanied by Bid security made payable to "
        "Owner in an amount of 5 percent of Bidder's maximum Bid price "
        "(determined by adding the base bid and all alternates) and in the "
        "form of a Bid bond."])
    at["contract_time"] = m.doc("AGREEMENT", [
        "ARTICLE 4 - CONTRACT TIMES",
        "4.03 Contract Times: Days",
        "A. The Work will be substantially complete within 170 days after "
        "the date when the Contract Times commence to run as provided in "
        "Paragraph 4.01 of the General Conditions."])
    at["ld"] = m.doc("AGREEMENT", [
        "4.05 Liquidated Damages",
        "A. Contractor and Owner recognize that time is of the essence. "
        "Accordingly, instead of requiring any such proof, Owner and "
        "Contractor agree that as liquidated damages for delay (but not as "
        "a penalty):",
        "1. Substantial Completion: Contractor shall pay Owner $200 for "
        "each day that expires after the time (as duly adjusted pursuant to "
        "the Contract) specified above for Substantial Completion, until "
        "the Work is substantially complete.",
        "2. Completion of Remaining Work: After Substantial Completion, if "
        "Contractor shall neglect, refuse, or fail to complete the remaining "
        "Work within the Contract Times for completion and readiness for "
        "final payment, Contractor shall pay Owner $100 for each day that "
        "expires after such time until the Work is completed and ready for "
        "final payment."])
    at["retainage"] = m.doc("AGREEMENT", [
        "ARTICLE 6 - PAYMENT PROCEDURES",
        "1. Prior to Substantial Completion, progress payments will be made "
        "in an amount equal to the percentage indicated below:",
        "a. 95 percent of the value of the Work completed (with the balance "
        "being retainage); and",
        "b. 95 percent of cost of materials and equipment not incorporated "
        "in the Work (with the balance being retainage)."])
    m.section("03 30 00", "CAST-IN-PLACE CONCRETE", _CONCRETE)
    return m.d, at
