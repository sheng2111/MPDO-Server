import io
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT

def _fmt(d):
    if not d: return "—"
    try:
        return d.strftime("%m/%d/%Y")
    except:
        return str(d)

def application_pdf(request, pk):
    from .models import Application
    try:
        app = Application.objects.get(pk=pk)
    except Application.DoesNotExist:
        return HttpResponse("Not found", status=404)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=12*mm, bottomMargin=12*mm, leftMargin=14*mm, rightMargin=14*mm,
                            title=f"MPDC_{app.application_no}", author="MPDC Tagbina")
    styles = getSampleStyleSheet()
    s_title = ParagraphStyle('title', parent=styles['Normal'], alignment=TA_CENTER, fontSize=9, leading=11, textColor=colors.HexColor('#1e3a5f'), spaceAfter=4)
    s_h1 = ParagraphStyle('h1', parent=styles['Normal'], alignment=TA_CENTER, fontSize=8, leading=10, textColor=colors.black, fontName='Helvetica-Bold', spaceAfter=2)
    s_small = ParagraphStyle('small', parent=styles['Normal'], fontSize=7, leading=8, textColor=colors.black)
    s_cell = ParagraphStyle('cell', parent=styles['Normal'], fontSize=6.5, leading=7, textColor=colors.black)
    s_bold = ParagraphStyle('cellb', parent=s_cell, fontName='Helvetica-Bold', fontSize=6.5)
    s_cond = ParagraphStyle('cond', parent=styles['Normal'], fontSize=6.5, leading=8, alignment=TA_JUSTIFY, spaceBefore=3)

    story = []

    def header():
        # year from created_at
        year = app.created_at.year if app.created_at else timezone.now().year
        hdr = f"""<font size=7>Republic of the Philippines<br/>Province of Surigao del Sur<br/><b><font size=8>MUNICIPALITY OF TAGBINA</font></b><br/>- {year} -<br/><b>Office of the Municipal Planning and Development Coordinator</b></font>"""
        story.append(Paragraph(hdr, s_h1))
        story.append(Spacer(1, 6))

    # Page 1 — Evaluation
    header()
    story.append(Paragraph('<b><font color="#1e3a5f">EVALUATION REPORT</font></b>', ParagraphStyle('eval', parent=s_h1, fontSize=9, borderWidth=0.5, borderColor=colors.HexColor('#1e3a5f'))))
    story.append(Spacer(1, 4))

    def row(label, val, col=2):
        return [Paragraph(f"<b>{label}</b><br/>{val or '—'}", s_cell)]

    # A
    story.append(Paragraph("A. APPLICANT AND PROJECT INFORMATION", ParagraphStyle('sec', parent=s_small, alignment=TA_CENTER, backColor=colors.HexColor('#e9e9e9'), fontName='Helvetica-Bold', borderPadding=(2,2,2))))
    t = Table([
        [Paragraph(f"<b>1. NAME OF APPLICANT</b><br/>{app.applicant_name or '—'}", s_cell), Paragraph(f"<b>2. NAME OF CORPORATION</b><br/>{app.corporation_name or '—'}", s_cell)],
        [Paragraph(f"<b>3. ADDRESS OF APPLICANT</b><br/>{app.applicant_address or '—'}" + (f"<br/>Contact: {app.applicant_contact}" if app.applicant_contact else ""), s_cell),
         Paragraph(f"<b>4. ADDRESS OF CORPORATION</b><br/>{app.corporation_address or '—'}" + (f"<br/>Contact: {app.corporation_contact}" if app.corporation_contact else ""), s_cell)],
        [Paragraph(f"<b>5. PROJECT TYPE</b><br/>{app.project_type or '—'}", s_cell), Paragraph(f"<b>6. AREA</b><br/>LOT: {app.lot_area or '**'}  BLDG: {app.bldg_area or '**'}", s_cell), Paragraph(f"<b>7. LOCATION</b><br/>{app.location or '—'}", s_cell)],
    ], colWidths=[55*mm, 40*mm, 70*mm])
    t.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.4, colors.black), ('VALIGN', (0,0), (-1,-1), 'TOP'), ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e9e9e9'))]))
    story.append(t)

    story.append(Paragraph("B. PROJECT EVALUATION", ParagraphStyle('sec2', parent=s_small, alignment=TA_CENTER, backColor=colors.HexColor('#e9e9e9'), fontName='Helvetica-Bold', borderPadding=(2,2,2))))
    t2 = Table([
        [Paragraph(f"<b>8. LIFE SPAN</b><br/>{app.project_life_span}", s_cell), Paragraph(f"<b>9. SIGNIFICANCE</b><br/>{app.project_significance}", s_cell), Paragraph(f"<b>10-12. CLASS / RIGHT / ZONING</b><br/>{app.project_classification or '—'} / {app.right_over or '—'} / {app.site_zoning or '—'}", s_cell)],
    ], colWidths=[55*mm, 40*mm, 70*mm])
    t2.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.4, colors.black), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    story.append(t2)

    story.append(Paragraph("C. LEGAL BASES FOR EVALUATION AND RECOMMENDATION DECISION", ParagraphStyle('sec3', parent=s_small, alignment=TA_CENTER, backColor=colors.HexColor('#e9e9e9'), fontName='Helvetica-Bold', borderPadding=(2,2,2))))
    t3 = Table([
        [Paragraph(f"<b>13. LAND USES VICINITY</b><br/>{app.land_uses_vicinity or '—'}<br/><font size=6>100 meters (local) 1 km (national)</font>", s_cell), Paragraph(f"<b>15. FINDINGS</b><br/>{app.findings or '—'}", s_cell)],
        [Paragraph(f"<b>14. LEGAL BASES</b><br/>{app.legal_bases or '—'}", s_cell), Paragraph(f"<b>16. DECISION</b><br/>{app.decision_recommended or '—'}", s_cell)],
    ], colWidths=[82*mm, 83*mm])
    t3.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.4, colors.black), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    story.append(t3)

    story.append(Paragraph("D. SITE INSPECTION FINDINGS", ParagraphStyle('sec4', parent=s_small, alignment=TA_CENTER, backColor=colors.HexColor('#e9e9e9'), fontName='Helvetica-Bold', borderPadding=(2,2,2))))
    t4 = Table([
        [Paragraph(f"<b>17. DATE OF INSPECTION</b><br/>{_fmt(app.date_of_inspection)}", s_cell), Paragraph(f"<b>18. STATUS</b><br/>{app.project_status or '—'}", s_cell), Paragraph(f"<b>21. ABUTTING</b><br/>NORTH: {app.north_lot or '______'}&nbsp;&nbsp;&nbsp;&nbsp;SOUTH: {app.south_lot or '______'}<br/>EAST: {app.east_lot or '______'}&nbsp;&nbsp;&nbsp;&nbsp;WEST: {app.west_lot or '______'}", s_cell)],
        [Paragraph(f"<b>19. INFO TRUE?</b><br/>{'Yes' if app.area_info_true else 'No'}", s_cell), Paragraph(f"<b>20. USES/DISTANCE</b><br/>Urban/Hiway/Hall/Market/School", s_cell), Paragraph(f"<b>22. WITHIN</b><br/>{app.land_uses_within or '—'} / {app.crop_type or '—'} / {app.tenancy_status or '—'}", s_cell)],
    ], colWidths=[55*mm, 55*mm, 55*mm])
    t4.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.4, colors.black), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    story.append(t4)
    story.append(Spacer(1, 10))
    story.append(Paragraph("APPROVED BY:<br/><br/><b>EDGAR G. DONOZO</b><br/>EMS-I/OIC-MPDO", ParagraphStyle('appr', parent=s_small, alignment=TA_RIGHT, fontName='Helvetica-Bold', rightIndent=24)))
    # Page break only if approved
    if (app.decision_recommended or "").lower() == "approved":
        story.append(PageBreak())
        # Page 2 — Locational Clearance
        header()
        story.append(Paragraph('<b><font color="#1a1a1a">L O C A T I O N A L &nbsp; C L E A R A N C E</font></b>', ParagraphStyle('loc', parent=s_h1, backColor=colors.HexColor('#8fd14f'), borderWidth=0.5, borderColor=colors.HexColor('#c49a0f'), borderPadding=(4,8,4))))
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"Application No.: {app.application_no} &nbsp;&nbsp; Decision No.: {app.decision_no}<br/>Date of Receipt: {_fmt(app.date_of_receipt)} &nbsp;&nbsp; Date of Issue: {_fmt(app.date_of_issue)}", s_small))
        t5 = Table([
            [Paragraph(f"<b>APPLICANT</b><br/>{app.applicant_name or '—'}", s_cell), Paragraph(f"<b>NAME OF CORPORATION</b><br/>{app.corporation_name or '—'}", s_cell)],
            [Paragraph(f"<b>ADDRESS / TEL</b><br/>{app.applicant_address or '—'}" + (f"<br/>Tel: {app.applicant_contact}" if app.applicant_contact else ""), s_cell), Paragraph(f"<b>ADDRESS / TEL</b><br/>{app.corporation_address or '—'}" + (f"<br/>Tel: {app.corporation_contact}" if app.corporation_contact else ""), s_cell)],
            [Paragraph(f"<b>NAME/TYPE OF PROJECT</b><br/>{app.project_name or '—'}", s_cell), Paragraph(f"<b>PROJECT LOCATION</b><br/>{app.project_location or app.location or '—'}", s_cell)],
            [Paragraph(f"<b>RIGHT OVER LAND</b><br/>{app.right_over_land or app.right_over or '—'}", s_cell), Paragraph(f"<b>BUILDING AREA</b><br/>{app.building_area or app.bldg_area or '—'} sq.m", s_cell)],
        ], colWidths=[82*mm, 83*mm])
        t5.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.4, colors.HexColor('#1e3a5f')), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
        story.append(t5)
        story.append(Spacer(1, 4))
        for title, items in [("CONDITIONS:", ["All conditions stipulated herein form part of this decision and are subject to monitoring.","Non-compliance therewith shall be a cause for cancellation or legal action.","The applicable requirements of government agencies and applicable provisions of existing laws shall be complied with.","No activity other than that applied for and granted shall be conducted within the project site.","No major expansion, alteration and/or improvement shall be introduced without prior clearance from this office.","This decision shall not be construed as a certification of ownership over the parcel(s) of land subject of this decision.","Any misrepresentation, false statement or allegation material to the issuance of the decision shall be sufficient cause of its revocation."],), ("ADDITIONAL CONDITIONS:", ["Provisions as to setbacks, road right-of-way, yard requirements, bulk, easement, area, height and other restrictions shall strictly conform with the requirements of the National Building Code of the Philippines (PD 1096) and other related laws on the discretion of the Municipality Building Official.","This decision shall be considered automatically revoked if project is not commenced within one (1) year from date of issue of this decision."] )]:
            story.append(Paragraph(f"<b>{title}</b>", s_small))
            for c in items:
                story.append(Paragraph(f"✓ &nbsp; {c}", s_cond))
        story.append(Spacer(1, 10))
        story.append(Paragraph("Approved by:<br/><br/><b>EDGAR G. DONOZO</b><br/>EMS-I/OIC-MPDO", ParagraphStyle('appr2', parent=s_small, alignment=TA_RIGHT, fontName='Helvetica-Bold', rightIndent=24)))
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"OR NO.: {app.or_no or '—'}<br/>Date Issued: {_fmt(app.or_date_issued) or _fmt(app.date_of_issue)}<br/>Issued at: MTO-Tagbina<br/>Amount: Php {app.or_amount or '—'}", s_small))

    doc.build(story)
    pdf = buf.getvalue()
    buf.close()
    resp = HttpResponse(pdf, content_type="application/pdf")
    fname = f"MPDC_{app.application_no or app.pk}_{'2pages' if (app.decision_recommended or '').lower()=='approved' else '1page'}.pdf"
    resp['Content-Disposition'] = f'attachment; filename="{fname}"'
    return resp
